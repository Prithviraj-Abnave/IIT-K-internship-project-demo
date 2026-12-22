import json
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.models.workspace import (
    Branch,
    Comment,
    MergeConflictLog,
    ReviewApproval,
    ReviewRequest,
    Revision,
)
from app.schemas.workspace import (
    BranchCreateIn,
    BranchDiffOut,
    BranchOut,
    CaseRevisionsStateOut,
    ClauseDiffItem,
    ClauseItem,
    MergeBranchIn,
    MergeResultOut,
    RestoreRevisionIn,
    ReviewApprovalOut,
    ReviewDecisionIn,
    ReviewRequestCreateIn,
    ReviewRequestDetailOut,
    RevisionCreateIn,
    RevisionOut,
)
from app.services.base_service import (
    BaseWorkspaceService,
    clauses_from_revision,
    clauses_to_dicts,
    new_id,
)
from app.services.document_utils import dump_content_json
from app.services.merge_engine import (
    compute_clauses_hash,
    compute_merged_preview_hash,
    find_lca_revision,
    is_approval_valid_for_snapshot,
    three_way_diff_clauses,
)


class MergeAndRevisionService(BaseWorkspaceService):
    """Git-style immutable revisions, branches, DAG LCA 3-way diff, exact-snapshot approvals, and atomic merges."""

    def _to_revision_out(self, rev: Revision, author_name: str) -> RevisionOut:
        return RevisionOut(
            id=rev.id,
            revision_uid=rev.revision_uid,
            branch_id=rev.branch_id,
            parent_revision_id=rev.parent_revision_id,
            base_revision_id=rev.base_revision_id,
            author_user_id=rev.author_user_id,
            author_name=author_name,
            summary=rev.summary,
            request_id=rev.request_id,
            clauses=clauses_from_revision(rev),
            created_at=rev.created_at,
        )

    def create_revision(
        self,
        user_id: Optional[str],
        document_id: str,
        payload: RevisionCreateIn,
        authorization: Optional[str] = None,
    ) -> RevisionOut:
        from app.models.workspace import Document

        doc = self.db.get(Document, document_id)
        if not doc:
            raise HTTPException(status_code=403, detail="Access denied or document unavailable.")
        actor, case, _ = self._require_case_access(
            user_id, doc.case_id, {"partner", "editor"}, authorization=authorization
        )

        branch = self.db.scalar(
            select(Branch).where(Branch.id == payload.branch_id, Branch.case_id == case.id)
        )
        if not branch:
            raise HTTPException(status_code=404, detail="Target branch not found in this case.")

        # Idempotent retry check: if request_id already saved on this branch, return it once!
        if payload.request_id:
            existing_rev = self.db.scalar(
                select(Revision).where(
                    Revision.branch_id == branch.id, Revision.request_id == payload.request_id
                )
            )
            if existing_rev:
                return self._to_revision_out(existing_rev, actor.full_name)

        if (
            payload.base_revision_id
            and branch.head_revision_id
            and payload.base_revision_id != branch.head_revision_id
        ):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"Revision conflict: branch '{branch.name}' advanced to "
                    f"{branch.head_revision_id} since base {payload.base_revision_id}."
                ),
            )

        c_dicts = clauses_to_dicts(payload.clauses)
        rev = Revision(
            id=new_id("REV"),
            branch_id=branch.id,
            parent_revision_id=branch.head_revision_id,
            base_revision_id=payload.base_revision_id or branch.head_revision_id,
            author_user_id=actor.id,
            summary=payload.summary.strip(),
            request_id=payload.request_id,
            content_json=dump_content_json(c_dicts),
            content_hash=compute_clauses_hash(c_dicts),
        )
        self.db.add(rev)
        self.db.flush()
        branch.head_revision_id = rev.id

        # Invalidate any Approved review requests where this branch is source OR target
        open_reviews = self.db.scalars(
            select(ReviewRequest).where(
                ReviewRequest.case_id == case.id,
                ReviewRequest.status.in_(["Approved", "In Review"]),
            )
        ).all()
        for rr in open_reviews:
            if rr.source_branch_id == branch.id or rr.target_branch_id == branch.id:
                if rr.source_branch_id == branch.id:
                    rr.head_revision_id = rev.id
                if rr.status == "Approved":
                    rr.status = "In Review"

        self._log_event(
            firm_id=case.firm_id,
            case_id=case.id,
            actor_user_id=actor.id,
            event_type="revision_saved",
            summary=f"Saved revision {rev.id} on branch '{branch.name}': {rev.summary}",
            request_id=payload.request_id,
        )
        self.db.commit()
        return self._to_revision_out(rev, actor.full_name)

    def restore_revision(
        self,
        user_id: Optional[str],
        revision_id: str,
        payload: RestoreRevisionIn,
        authorization: Optional[str] = None,
    ) -> RevisionOut:
        old_rev = self.db.get(Revision, revision_id)
        if not old_rev:
            raise HTTPException(status_code=404, detail="Revision not found.")
        target_branch = self.db.get(Branch, payload.branch_id)
        if not target_branch:
            raise HTTPException(status_code=404, detail="Target branch not found.")
        actor, case, _ = self._require_case_access(
            user_id, target_branch.case_id, {"partner", "editor"}, authorization=authorization
        )

        new_rev = Revision(
            id=new_id("REV"),
            branch_id=target_branch.id,
            parent_revision_id=target_branch.head_revision_id,
            base_revision_id=old_rev.id,
            author_user_id=actor.id,
            summary=(payload.summary or f"Restored content from revision {old_rev.id}").strip(),
            content_json=old_rev.content_json,
            content_hash=old_rev.content_hash,
        )
        self.db.add(new_rev)
        self.db.flush()
        target_branch.head_revision_id = new_rev.id
        self._log_event(
            firm_id=case.firm_id,
            case_id=case.id,
            actor_user_id=actor.id,
            event_type="revision_restored",
            summary=f"Restored revision {old_rev.id} as new immutable revision {new_rev.id}.",
        )
        self.db.commit()
        return self._to_revision_out(new_rev, actor.full_name)

    def _build_review_detail(
        self, rr: ReviewRequest, branch_map: dict[str, Branch], user_names: dict[str, str]
    ) -> ReviewRequestDetailOut:
        src_branch = branch_map.get(rr.source_branch_id)
        tgt_branch = branch_map.get(rr.target_branch_id)
        current_src_head = src_branch.head_revision_id if src_branch else rr.head_revision_id
        current_tgt_head = tgt_branch.head_revision_id if tgt_branch else None

        approvals_out: list[ReviewApprovalOut] = []
        is_head_approved = False
        sorted_approvals = sorted(rr.approvals, key=lambda a: (a.created_at, a.id), reverse=True)
        for idx, app_row in enumerate(sorted_approvals):
            target_matches = (
                app_row.target_revision_id is None
                or current_tgt_head is None
                or app_row.target_revision_id == current_tgt_head
            )
            is_stale = (
                app_row.decision == "Approved"
                and (
                    (app_row.approved_revision_id != current_src_head)
                    or not target_matches
                )
            )
            if idx == 0 and app_row.decision == "Approved" and not is_stale:
                is_head_approved = True
            approvals_out.append(
                ReviewApprovalOut(
                    id=app_row.id,
                    approver_user_id=app_row.approver_user_id,
                    approver_name=user_names.get(app_row.approver_user_id, app_row.approver_user_id),
                    approved_revision_id=app_row.approved_revision_id,
                    target_revision_id=app_row.target_revision_id,
                    merged_content_hash=app_row.merged_content_hash,
                    decision=app_row.decision,
                    note=app_row.note,
                    is_stale=is_stale,
                    created_at=app_row.created_at,
                )
            )

        return ReviewRequestDetailOut(
            id=rr.id,
            case_id=rr.case_id,
            title=rr.title,
            status=rr.status,
            source_branch_id=rr.source_branch_id,
            source_branch_name=src_branch.name if src_branch else rr.source_branch_id,
            target_branch_id=rr.target_branch_id,
            target_branch_name=tgt_branch.name if tgt_branch else rr.target_branch_id,
            base_revision_id=rr.base_revision_id,
            head_revision_id=current_src_head,
            requested_by_user_id=rr.requested_by_user_id,
            requested_by_name=user_names.get(rr.requested_by_user_id or "", "Workspace Member"),
            is_head_approved=is_head_approved,
            approvals=approvals_out,
            created_at=rr.created_at,
        )

    def get_case_revisions_state(
        self, user_id: Optional[str], case_id: str, authorization: Optional[str] = None
    ) -> CaseRevisionsStateOut:
        _, case, membership = self._require_case_access(
            user_id, case_id, authorization=authorization
        )
        branches = self._get_case_branches(case_id)
        branch_map = {b.id: b for b in branches}
        user_names = self._user_names_map()

        branch_ids = [b.id for b in branches]
        revisions: list[RevisionOut] = []
        if branch_ids:
            rev_rows = self.db.scalars(
                select(Revision)
                .where(Revision.branch_id.in_(branch_ids))
                .order_by(Revision.created_at.desc())
            ).all()
            revisions = [
                self._to_revision_out(r, user_names.get(r.author_user_id or "", "System"))
                for r in rev_rows
            ]

        rr_rows = self.db.scalars(
            select(ReviewRequest)
            .options(selectinload(ReviewRequest.approvals))
            .where(ReviewRequest.case_id == case_id)
            .order_by(ReviewRequest.created_at.desc())
        ).all()
        reviews = [self._build_review_detail(rr, branch_map, user_names) for rr in rr_rows]

        return CaseRevisionsStateOut(
            case_id=case.id,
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
            revisions=revisions,
            review_requests=reviews,
            user_role=membership.role,
        )

    def create_branch(
        self,
        user_id: Optional[str],
        case_id: str,
        payload: BranchCreateIn,
        authorization: Optional[str] = None,
    ) -> BranchOut:
        actor, case, _ = self._require_case_access(
            user_id, case_id, {"partner", "editor"}, authorization=authorization
        )
        branch_name = payload.name.strip()
        existing = self.db.scalar(
            select(Branch).where(Branch.case_id == case_id, Branch.name == branch_name)
        )
        if existing:
            raise HTTPException(status_code=409, detail=f"Branch '{branch_name}' already exists.")

        main_branch = self.db.scalar(
            select(Branch).where(Branch.case_id == case_id, Branch.is_default.is_(True))
        )
        base_rev_id = payload.base_revision_id or (main_branch.head_revision_id if main_branch else None)
        base_rev = self.db.get(Revision, base_rev_id) if base_rev_id else None

        branch = Branch(
            id=new_id("BR"),
            case_id=case_id,
            document_id=payload.document_id,
            name=branch_name,
            is_default=False,
        )
        self.db.add(branch)
        self.db.flush()

        seed_rev = Revision(
            id=new_id("REV"),
            branch_id=branch.id,
            parent_revision_id=base_rev.id if base_rev else None,
            base_revision_id=base_rev.id if base_rev else None,
            author_user_id=actor.id,
            summary=f"Created branch '{branch_name}' from {base_rev.id if base_rev else 'workspace'}",
            content_json=base_rev.content_json if base_rev else dump_content_json([]),
            content_hash=base_rev.content_hash if base_rev else None,
        )
        self.db.add(seed_rev)
        self.db.flush()
        branch.head_revision_id = seed_rev.id

        self._log_event(
            firm_id=case.firm_id,
            case_id=case_id,
            actor_user_id=actor.id,
            event_type="branch_created",
            summary=f"Created branch '{branch_name}' from {base_rev.id if base_rev else 'empty'}.",
        )
        self.db.commit()
        return BranchOut(
            id=branch.id,
            case_id=branch.case_id,
            document_id=branch.document_id,
            name=branch.name,
            is_default=branch.is_default,
            head_revision_id=branch.head_revision_id,
        )

    def create_review_request(
        self,
        user_id: Optional[str],
        case_id: str,
        payload: ReviewRequestCreateIn,
        authorization: Optional[str] = None,
    ) -> ReviewRequestDetailOut:
        actor, case, _ = self._require_case_access(
            user_id, case_id, {"partner", "editor"}, authorization=authorization
        )
        src_branch = self.db.scalar(
            select(Branch).where(Branch.id == payload.source_branch_id, Branch.case_id == case_id)
        )
        if not src_branch:
            raise HTTPException(status_code=404, detail="Source branch not found.")
        if src_branch.is_default:
            raise HTTPException(status_code=400, detail="Cannot submit the default main branch for review.")

        if payload.target_branch_id:
            tgt_branch = self.db.scalar(
                select(Branch).where(Branch.id == payload.target_branch_id, Branch.case_id == case_id)
            )
        else:
            tgt_branch = self.db.scalar(
                select(Branch).where(Branch.case_id == case_id, Branch.is_default.is_(True))
            )
        if not tgt_branch:
            raise HTTPException(status_code=404, detail="Target branch not found.")

        rr = ReviewRequest(
            id=new_id("RR"),
            case_id=case_id,
            source_branch_id=src_branch.id,
            target_branch_id=tgt_branch.id,
            base_revision_id=tgt_branch.head_revision_id,
            head_revision_id=src_branch.head_revision_id,
            requested_by_user_id=actor.id,
            title=payload.title.strip(),
            status="In Review",
        )
        self.db.add(rr)
        self._log_event(
            firm_id=case.firm_id,
            case_id=case_id,
            actor_user_id=actor.id,
            event_type="review_requested",
            summary=f"Requested partner review for '{src_branch.name}': {rr.title}",
        )
        self.db.commit()

        self.db.expire_all()
        rr_loaded = self.db.scalar(
            select(ReviewRequest)
            .options(selectinload(ReviewRequest.approvals))
            .where(ReviewRequest.id == rr.id)
        )
        branch_map = {b.id: b for b in self._get_case_branches(case_id)}
        return self._build_review_detail(rr_loaded, branch_map, self._user_names_map())

    def submit_review_decision(
        self,
        user_id: Optional[str],
        review_id: str,
        payload: ReviewDecisionIn,
        authorization: Optional[str] = None,
    ) -> ReviewRequestDetailOut:
        rr = self.db.scalar(
            select(ReviewRequest)
            .options(selectinload(ReviewRequest.approvals))
            .where(ReviewRequest.id == review_id)
        )
        if not rr:
            raise HTTPException(status_code=404, detail="Review request not found.")
        actor, case, _ = self._require_case_access(
            user_id, rr.case_id, {"partner"}, authorization=authorization
        )

        # Idempotent retry check for same request_id
        if payload.request_id:
            dup = next((a for a in rr.approvals if a.request_id == payload.request_id), None)
            if dup:
                branch_map = {b.id: b for b in self._get_case_branches(case.id)}
                return self._build_review_detail(rr, branch_map, self._user_names_map())

        src_branch = self.db.get(Branch, rr.source_branch_id)
        tgt_branch = self.db.get(Branch, rr.target_branch_id)
        exact_src_head = payload.approved_revision_id or (
            src_branch.head_revision_id if src_branch else rr.head_revision_id
        )
        exact_tgt_head = payload.target_revision_id or (
            tgt_branch.head_revision_id if tgt_branch else None
        )

        if src_branch and src_branch.head_revision_id and exact_src_head != src_branch.head_revision_id:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"Cannot approve stale source revision {exact_src_head}; "
                    f"current branch head is {src_branch.head_revision_id}."
                ),
            )
        if tgt_branch and tgt_branch.head_revision_id and exact_tgt_head != tgt_branch.head_revision_id:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"Cannot approve stale target revision {exact_tgt_head}; "
                    f"current target head is {tgt_branch.head_revision_id}."
                ),
            )

        diff = self.get_branch_diff(
            actor.id,
            rr.source_branch_id,
            target_branch_id=rr.target_branch_id,
            resolutions=payload.resolutions,
        )
        preview_hash = payload.merged_content_hash or diff.merged_content_hash
        if payload.merged_content_hash and payload.merged_content_hash != diff.merged_content_hash:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Combined draft wording changed since preview was opened. Refresh preview and approve again.",
            )

        # Append approval row (preserving earlier approvals in history)
        self.db.add(
            ReviewApproval(
                review_request_id=rr.id,
                approver_user_id=actor.id,
                approved_revision_id=exact_src_head,
                target_revision_id=exact_tgt_head,
                merged_content_hash=preview_hash,
                resolutions_json=json.dumps(payload.resolutions or {}, sort_keys=True),
                request_id=payload.request_id,
                decision=payload.decision,
                note=payload.note,
            )
        )

        rr.head_revision_id = exact_src_head
        rr.status = "Approved" if payload.decision == "Approved" else "Changes Requested"

        self._log_event(
            firm_id=case.firm_id,
            case_id=case.id,
            actor_user_id=actor.id,
            event_type="review_decision",
            summary=f"Partner {actor.full_name} set review '{rr.title}' to {rr.status} (src {exact_src_head}, tgt {exact_tgt_head}).",
            request_id=payload.request_id,
        )
        self.db.commit()

        self.db.expire_all()
        rr_loaded = self.db.scalar(
            select(ReviewRequest)
            .options(selectinload(ReviewRequest.approvals))
            .where(ReviewRequest.id == rr.id)
        )
        branch_map = {b.id: b for b in self._get_case_branches(case.id)}
        return self._build_review_detail(rr_loaded, branch_map, self._user_names_map())

    def get_branch_diff(
        self,
        user_id: Optional[str],
        branch_id: str,
        target_branch_id: Optional[str] = None,
        resolutions: Optional[dict[str, str]] = None,
        authorization: Optional[str] = None,
    ) -> BranchDiffOut:
        src_branch = self.db.get(Branch, branch_id)
        if not src_branch:
            raise HTTPException(status_code=404, detail="Source branch not found.")
        self._require_case_access(user_id, src_branch.case_id, authorization=authorization)

        if target_branch_id:
            tgt_branch = self.db.scalar(
                select(Branch).where(Branch.id == target_branch_id, Branch.case_id == src_branch.case_id)
            )
        else:
            tgt_branch = self.db.scalar(
                select(Branch).where(Branch.case_id == src_branch.case_id, Branch.is_default.is_(True))
            )
        if not tgt_branch:
            raise HTTPException(status_code=404, detail="Target branch not found.")

        src_head = self.db.get(Revision, src_branch.head_revision_id) if src_branch.head_revision_id else None
        tgt_head = self.db.get(Revision, tgt_branch.head_revision_id) if tgt_branch.head_revision_id else None

        base_rev_id = find_lca_revision(
            self.db,
            src_branch.head_revision_id,
            tgt_branch.head_revision_id,
        )
        if not base_rev_id:
            return BranchDiffOut(
                source_branch_id=src_branch.id,
                source_branch_name=src_branch.name,
                target_branch_id=tgt_branch.id,
                target_branch_name=tgt_branch.name,
                base_revision_id=None,
                source_head_revision_id=src_branch.head_revision_id,
                target_head_revision_id=tgt_branch.head_revision_id,
                merged_content_hash="",
                has_conflicts=True,
                is_approved_for_head=False,
                error_reason="No clear shared starting version found in revision history. Cannot merge safely.",
                diffs=[],
            )

        base_rev = self.db.get(Revision, base_rev_id)

        # Gather open comments on the case grouped by paragraph_id / anchor
        open_cmts = self.db.scalars(
            select(Comment).where(
                Comment.case_id == src_branch.case_id, Comment.status == "open"
            )
        ).all()
        comments_by_clause: dict[str, list[dict]] = {}
        for c in open_cmts:
            key = c.paragraph_id or (c.anchor_location.split(" ")[0] if c.anchor_location else "")
            if key:
                comments_by_clause.setdefault(key, []).append(
                    {"id": c.id, "body": c.body, "anchor_location": c.anchor_location}
                )

        raw_diffs, has_conflicts = three_way_diff_clauses(
            [c.model_dump() for c in clauses_from_revision(base_rev)],
            [c.model_dump() for c in clauses_from_revision(src_head)],
            [c.model_dump() for c in clauses_from_revision(tgt_head)],
            open_comments_by_clause=comments_by_clause,
        )
        merged_hash = compute_merged_preview_hash(raw_diffs, resolutions=resolutions)
        diffs = [ClauseDiffItem(**d) for d in raw_diffs]

        rr = self.db.scalar(
            select(ReviewRequest)
            .options(selectinload(ReviewRequest.approvals))
            .where(
                ReviewRequest.source_branch_id == src_branch.id,
                ReviewRequest.target_branch_id == tgt_branch.id,
                ReviewRequest.status == "Approved",
            )
            .order_by(ReviewRequest.created_at.desc())
        )
        is_approved_for_head = bool(
            rr
            and is_approval_valid_for_snapshot(
                rr.approvals,
                src_branch.head_revision_id,
                tgt_branch.head_revision_id,
                merged_hash,
            )
        )

        return BranchDiffOut(
            source_branch_id=src_branch.id,
            source_branch_name=src_branch.name,
            target_branch_id=tgt_branch.id,
            target_branch_name=tgt_branch.name,
            base_revision_id=base_rev.id if base_rev else None,
            source_head_revision_id=src_branch.head_revision_id,
            target_head_revision_id=tgt_branch.head_revision_id,
            merged_content_hash=merged_hash,
            has_conflicts=has_conflicts,
            is_approved_for_head=is_approved_for_head,
            diffs=diffs,
        )

    def merge_branch(
        self,
        user_id: Optional[str],
        branch_id: str,
        payload: MergeBranchIn,
        authorization: Optional[str] = None,
    ) -> MergeResultOut:
        src_branch = self.db.get(Branch, branch_id)
        if not src_branch:
            raise HTTPException(status_code=404, detail="Source branch not found.")
        actor, case, _ = self._require_case_access(
            user_id, src_branch.case_id, {"partner"}, authorization=authorization
        )

        # Idempotent merge retry check via request_id
        if payload.request_id:
            existing_merge = self.db.scalar(
                select(Revision).where(Revision.request_id == payload.request_id)
            )
            if existing_merge:
                return MergeResultOut(
                    merged=True,
                    merge_revision_id=existing_merge.id,
                    message=f"Idempotent merge: already merged as revision {existing_merge.id}.",
                )

        diff = self.get_branch_diff(
            actor.id,
            branch_id,
            target_branch_id=payload.target_branch_id,
            resolutions=payload.resolutions,
        )
        if diff.error_reason:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=diff.error_reason)

        if not diff.is_approved_for_head:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "Partner approval of the exact current source version, target version, "
                    "and combined text is required before merging."
                ),
            )

        resolutions = payload.resolutions or {}
        reasons = payload.reasons or {}
        unresolved = [d for d in diff.diffs if d.has_conflict and d.clause_id not in resolutions]
        if unresolved:
            return MergeResultOut(
                merged=False,
                conflicts=unresolved,
                message=f"Merge blocked by {len(unresolved)} unresolved conflict(s). Supply resolutions to complete merge.",
            )

        src_head = self.db.get(Revision, src_branch.head_revision_id) if src_branch.head_revision_id else None
        tgt_branch = self.db.get(Branch, diff.target_branch_id)
        tgt_head = self.db.get(Revision, tgt_branch.head_revision_id) if tgt_branch.head_revision_id else None
        src_clause_map = {c.id: c for c in clauses_from_revision(src_head)}
        tgt_clause_map = {c.id: c for c in clauses_from_revision(tgt_head)}

        merged_clauses: list[ClauseItem] = []
        conflict_logs: list[MergeConflictLog] = []

        for d in diff.diffs:
            final_text = resolutions.get(d.clause_id) if d.has_conflict else d.merged_text
            if final_text is None:
                continue
            orig = src_clause_map.get(d.clause_id) or tgt_clause_map.get(d.clause_id)
            merged_clauses.append(
                ClauseItem(
                    id=d.clause_id,
                    heading=d.heading,
                    text=final_text,
                    source_ref=orig.source_ref if orig else "Merged",
                )
            )

        c_dicts = clauses_to_dicts(merged_clauses)
        merge_rev = Revision(
            id=new_id("REV"),
            branch_id=tgt_branch.id,
            parent_revision_id=tgt_branch.head_revision_id,
            second_parent_revision_id=src_branch.head_revision_id,
            base_revision_id=diff.base_revision_id,
            author_user_id=actor.id,
            summary=f"Merged branch '{src_branch.name}' into '{tgt_branch.name}'",
            request_id=payload.request_id,
            content_json=dump_content_json(c_dicts),
            content_hash=compute_clauses_hash(c_dicts),
        )

        # Atomic transaction: revision + conflict logs + branch head + review state + activity
        try:
            self.db.add(merge_rev)
            self.db.flush()

            approved_rr = self.db.scalar(
                select(ReviewRequest).where(
                    ReviewRequest.source_branch_id == src_branch.id,
                    ReviewRequest.target_branch_id == tgt_branch.id,
                    ReviewRequest.status == "Approved",
                )
            )
            for d in diff.diffs:
                if d.has_conflict:
                    conflict_logs.append(
                        MergeConflictLog(
                            id=new_id("MCONF"),
                            case_id=case.id,
                            review_request_id=approved_rr.id if approved_rr else None,
                            merge_revision_id=merge_rev.id,
                            clause_id=d.clause_id,
                            source_text=d.source_text,
                            target_text=d.target_text,
                            chosen_text=resolutions[d.clause_id],
                            reason=reasons.get(d.clause_id, "Resolved in merge preview"),
                            open_comments_json=json.dumps(d.open_comments),
                            resolved_by_user_id=actor.id,
                        )
                    )
            for cl in conflict_logs:
                self.db.add(cl)

            if payload.simulate_crash_before_commit:
                raise RuntimeError("Simulated backend crash during merge commit!")

            tgt_branch.head_revision_id = merge_rev.id
            if approved_rr:
                approved_rr.status = "Merged"

            self._log_event(
                firm_id=case.firm_id,
                case_id=case.id,
                actor_user_id=actor.id,
                event_type="branch_merged",
                summary=f"Merged '{src_branch.name}' into '{tgt_branch.name}' (revision {merge_rev.id}).",
                request_id=payload.request_id,
            )
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise

        return MergeResultOut(
            merged=True,
            merge_revision_id=merge_rev.id,
            message=f"Merged '{src_branch.name}' into '{tgt_branch.name}' as revision {merge_rev.id}.",
        )
