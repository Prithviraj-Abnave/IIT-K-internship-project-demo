from pathlib import Path
from typing import Optional

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.models.workspace import (
    Branch,
    Comment,
    Document,
    FactReview,
    Revision,
)
from app.schemas.workspace import (
    BranchOut,
    ClauseItem,
    CommentCreateIn,
    CommentOut,
    CommentUpdateIn,
    EditorStateOut,
    FactCorrectionIn,
    FactReviewItem,
)
from app.services.base_service import (
    BaseWorkspaceService,
    clauses_from_revision,
    clauses_to_dicts,
    new_id,
)
from app.services.doc_rich import (
    build_clauses_from_rich_file,
    export_rich_clauses_to_docx,
    extract_case_facts_structured,
)
from app.services.document_utils import resolve_source_file


class EditorService(BaseWorkspaceService):
    """Evidence-linked rich editor, structured fact review + lawyer corrections, and resilient comments."""

    def _resolve_doc_clauses(self, case_id: str, doc: Document, branch: Branch) -> list[ClauseItem]:
        primary_doc_id = self.db.scalar(
            select(Document.id).where(Document.case_id == case_id).order_by(Document.id)
        )
        # If branch has a head revision and either belongs to this doc or is the primary doc
        if branch.head_revision_id and (
            branch.document_id == doc.id or (branch.document_id is None and doc.id == primary_doc_id)
        ):
            rev = self.db.get(Revision, branch.head_revision_id)
            clauses = clauses_from_revision(rev)
            if clauses:
                return clauses

        if doc.versions:
            active_vers = [v for v in doc.versions if v.status != "pending_replacement_check"]
            target_ver = max(active_vers or doc.versions, key=lambda v: v.version_number)
            raw_clauses = build_clauses_from_rich_file(
                resolve_source_file(target_ver.source_path), target_ver.source_path
            )
            return [ClauseItem(**c) for c in raw_clauses]
        return []

    def _build_facts(self, case_id: str, doc: Document, clauses: list[ClauseItem]) -> list[FactReviewItem]:
        docs = list(
            self.db.scalars(
                select(Document)
                .options(selectinload(Document.versions))
                .where(Document.case_id == case_id)
                .order_by(Document.id)
            ).all()
        )
        docs_with_paths: list[tuple[str, str, int, Path]] = []
        version_meta: dict[tuple[str, int], tuple[bool, bool]] = {}

        for d in docs:
            active_vers = [v for v in d.versions if v.status != "pending_replacement_check"]
            for ver in sorted(active_vers or d.versions, key=lambda v: v.version_number, reverse=True):
                p = resolve_source_file(ver.source_path)
                docs_with_paths.append((d.id, d.file_name, ver.version_number, p))
                version_meta[(d.id, ver.version_number)] = (
                    getattr(ver, "is_archived", False) or ver.version_number < d.current_version_number,
                    not p.exists(),
                )

        user_names = self._user_names_map()
        corrections_rows = self.db.scalars(
            select(FactReview).where(FactReview.case_id == case_id, FactReview.document_id == doc.id)
        ).all()
        corrections = {
            r.detail_key: {
                "correction_value": r.correction_value,
                "correction_note": r.correction_note,
                "corrected_by_name": user_names.get(r.corrected_by_user_id or "", "Lawyer"),
                "is_partner_approved": r.is_partner_approved,
            }
            for r in corrections_rows
        }

        raw_facts = extract_case_facts_structured(
            docs_with_paths, [c.model_dump() for c in clauses], corrections
        )
        items: list[FactReviewItem] = []
        for rf in raw_facts:
            for link in rf.get("source_links", []):
                archived, missing = version_meta.get(
                    (link["document_id"], link["version_number"]), (False, False)
                )
                link["is_older_version"] = archived
                link["source_unavailable"] = missing
            items.append(FactReviewItem(**rf))
        return items

    def get_editor_state(
        self,
        user_id: Optional[str],
        case_id: str,
        branch_id: Optional[str] = None,
        document_id: Optional[str] = None,
        authorization: Optional[str] = None,
    ) -> EditorStateOut:
        _, case, membership = self._require_case_access(
            user_id, case_id, authorization=authorization
        )
        branches = self._get_case_branches(case_id)
        if not branches:
            raise HTTPException(status_code=404, detail="No branches found for case.")

        branch = next((b for b in branches if b.id == branch_id), None) if branch_id else branches[0]
        if not branch:
            raise HTTPException(status_code=404, detail=f"Branch '{branch_id}' not found in case.")

        docs = list(
            self.db.scalars(
                select(Document)
                .options(selectinload(Document.versions))
                .where(Document.case_id == case_id)
                .order_by(Document.id)
            ).all()
        )
        effective_doc_id = document_id or branch.document_id
        doc = (
            next((d for d in docs if d.id == effective_doc_id), None)
            if effective_doc_id
            else (docs[0] if docs else None)
        )
        if not doc:
            raise HTTPException(status_code=404, detail="No documents found in this case.")

        clauses = self._resolve_doc_clauses(case_id, doc, branch)
        clause_ids = {c.id for c in clauses}
        facts = self._build_facts(case_id, doc, clauses)
        user_names = self._user_names_map()

        comment_rows = self.db.scalars(
            select(Comment)
            .where(Comment.case_id == case_id, Comment.document_id == doc.id)
            .order_by(Comment.created_at.desc())
        ).all()

        comments: list[CommentOut] = []
        for c in comment_rows:
            # Keep branch-scoped comments separate when branch_id is set
            if c.branch_id and c.branch_id != branch.id:
                continue
            anchor_status = getattr(c, "anchor_status", "resolved")
            pid = getattr(c, "paragraph_id", None)
            if pid and pid not in clause_ids:
                anchor_status = "unresolved"
            comments.append(
                CommentOut(
                    id=c.id,
                    case_id=c.case_id,
                    document_id=c.document_id,
                    branch_id=c.branch_id,
                    revision_id=c.revision_id,
                    author_user_id=c.author_user_id,
                    author_name=user_names.get(c.author_user_id or "", "Workspace Member"),
                    paragraph_id=pid,
                    anchor_location=c.anchor_location,
                    quoted_text=getattr(c, "quoted_text", None),
                    anchor_status=anchor_status,
                    body=c.body,
                    status=c.status,
                    created_at=c.created_at,
                )
            )

        return EditorStateOut(
            case_id=case.id,
            document_id=doc.id,
            document_title=doc.title,
            branch_id=branch.id,
            branch_name=branch.name,
            head_revision_id=branch.head_revision_id,
            clauses=clauses,
            facts=facts,
            comments=comments,
            branches=[
                BranchOut(
                    id=b.id,
                    case_id=b.case_id,
                    document_id=b.document_id,
                    name=b.name,
                    is_default=b.is_default,
                    head_revision_id=b.head_revision_id,
                )
                for b in branches
            ],
            can_edit=membership.role in {"partner", "editor"},
            can_comment=membership.role in {"partner", "editor", "invited_reviewer"},
        )

    def save_fact_correction(
        self,
        user_id: Optional[str],
        case_id: str,
        payload: FactCorrectionIn,
        authorization: Optional[str] = None,
    ) -> list[FactReviewItem]:
        actor, case, _ = self._require_case_access(
            user_id, case_id, {"partner", "editor"}, authorization=authorization
        )
        doc = self.db.scalar(
            select(Document)
            .options(selectinload(Document.versions))
            .where(Document.id == payload.document_id, Document.case_id == case_id)
        )
        if not doc:
            raise HTTPException(status_code=404, detail="Document not found in case.")

        existing = self.db.scalar(
            select(FactReview).where(
                FactReview.case_id == case_id,
                FactReview.document_id == doc.id,
                FactReview.detail_key == payload.detail_key,
            )
        )
        if not existing:
            existing = FactReview(
                id=new_id("FACT"),
                case_id=case_id,
                document_id=doc.id,
                detail_key=payload.detail_key,
            )
            self.db.add(existing)

        existing.correction_value = payload.correction_value.strip() if payload.correction_value else None
        existing.correction_note = payload.correction_note.strip() if payload.correction_note else None
        existing.corrected_by_user_id = actor.id
        # Correction by a lawyer is NEVER partner approval
        existing.is_partner_approved = False

        self._log_event(
            firm_id=case.firm_id,
            case_id=case.id,
            actor_user_id=actor.id,
            event_type="fact_correction_saved",
            summary=f"Recorded lawyer correction for {payload.detail_key} (pending partner approval).",
        )
        self.db.commit()
        branches = self._get_case_branches(case_id)
        clauses = self._resolve_doc_clauses(case_id, doc, branches[0]) if branches else []
        return self._build_facts(case_id, doc, clauses)

    def export_approved_document(
        self,
        user_id: Optional[str],
        document_id: str,
        branch_id: Optional[str] = None,
        authorization: Optional[str] = None,
    ) -> tuple[bytes, str]:
        doc = self.db.scalar(
            select(Document).options(selectinload(Document.versions)).where(Document.id == document_id)
        )
        if not doc:
            raise HTTPException(status_code=403, detail="Access denied or document unavailable.")
        self._require_case_access(user_id, doc.case_id, authorization=authorization)

        branches = self._get_case_branches(doc.case_id)
        target_branch = None
        if branch_id:
            target_branch = next((b for b in branches if b.id == branch_id), None)
        if not target_branch:
            target_branch = next((b for b in branches if b.is_default), branches[0] if branches else None)
        if not target_branch:
            raise HTTPException(status_code=404, detail="No branch available to export.")

        clauses = self._resolve_doc_clauses(doc.case_id, doc, target_branch)
        docx_bytes = export_rich_clauses_to_docx(doc.title, clauses_to_dicts(clauses))
        safe_stem = Path(doc.file_name).stem or "approved_export"
        return docx_bytes, f"{safe_stem}_{target_branch.name.replace('/', '_')}.docx"

    def add_comment(
        self,
        user_id: Optional[str],
        document_id: str,
        payload: CommentCreateIn,
        authorization: Optional[str] = None,
    ) -> CommentOut:
        doc = self.db.get(Document, document_id)
        if not doc:
            raise HTTPException(status_code=403, detail="Access denied or document unavailable.")
        actor, case, _ = self._require_case_access(
            user_id, doc.case_id, {"partner", "editor", "invited_reviewer"}, authorization=authorization
        )
        pid = payload.paragraph_id or (
            payload.anchor_location.split(" ")[0] if payload.anchor_location else None
        )
        cmt = Comment(
            id=new_id("CMT"),
            case_id=case.id,
            document_id=doc.id,
            branch_id=payload.branch_id,
            revision_id=payload.revision_id,
            author_user_id=actor.id,
            paragraph_id=pid,
            anchor_location=payload.anchor_location.strip(),
            quoted_text=payload.quoted_text,
            anchor_status="resolved",
            body=payload.body.strip(),
            status="open",
        )
        self.db.add(cmt)
        self._log_event(
            firm_id=case.firm_id,
            case_id=case.id,
            actor_user_id=actor.id,
            event_type="comment_added",
            summary=f"Commented on '{cmt.anchor_location}' in {doc.title}.",
        )
        self.db.commit()
        return CommentOut(
            id=cmt.id,
            case_id=cmt.case_id,
            document_id=cmt.document_id,
            branch_id=cmt.branch_id,
            revision_id=cmt.revision_id,
            author_user_id=cmt.author_user_id,
            author_name=actor.full_name,
            paragraph_id=cmt.paragraph_id,
            anchor_location=cmt.anchor_location,
            quoted_text=cmt.quoted_text,
            anchor_status=cmt.anchor_status,
            body=cmt.body,
            status=cmt.status,
            created_at=cmt.created_at,
        )

    def update_comment_status(
        self,
        user_id: Optional[str],
        comment_id: str,
        payload: CommentUpdateIn,
        authorization: Optional[str] = None,
    ) -> CommentOut:
        cmt = self.db.get(Comment, comment_id)
        if not cmt:
            raise HTTPException(status_code=404, detail="Comment not found.")
        actor, case, _ = self._require_case_access(
            user_id, cmt.case_id, {"partner", "editor", "invited_reviewer"}, authorization=authorization
        )
        cmt.status = payload.status
        self._log_event(
            firm_id=case.firm_id,
            case_id=case.id,
            actor_user_id=actor.id,
            event_type="comment_updated",
            summary=f"Marked comment '{cmt.id}' as {payload.status}.",
        )
        self.db.commit()
        names = self._user_names_map()
        return CommentOut(
            id=cmt.id,
            case_id=cmt.case_id,
            document_id=cmt.document_id,
            branch_id=cmt.branch_id,
            revision_id=cmt.revision_id,
            author_user_id=cmt.author_user_id,
            author_name=names.get(cmt.author_user_id or "", "Workspace Member"),
            paragraph_id=cmt.paragraph_id,
            anchor_location=cmt.anchor_location,
            quoted_text=cmt.quoted_text,
            anchor_status=getattr(cmt, "anchor_status", "resolved"),
            body=cmt.body,
            status=cmt.status,
            created_at=cmt.created_at,
        )
