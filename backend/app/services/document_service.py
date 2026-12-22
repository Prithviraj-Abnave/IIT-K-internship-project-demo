import hashlib
from pathlib import Path
from typing import Optional

from fastapi import HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.core.config import ROOT_DIR
from app.models.workspace import (
    ActivityEvent,
    Branch,
    Case,
    CaseMembership,
    Document,
    DocumentVersion,
    Folder,
    ReviewRequest,
    User,
)
from app.schemas.workspace import (
    ActivityEventOut,
    BranchOut,
    CaseDetailOut,
    CaseMemberOut,
    CaseSummaryOut,
    DocumentOut,
    DocumentPreviewOut,
    DocumentUpdateIn,
    FolderCreateIn,
    FolderOut,
    FolderUpdateIn,
    ReviewRequestOut,
    SearchResultItemOut,
    SearchResultsOut,
)
from app.services.base_service import BaseWorkspaceService, new_id
from app.services.document_utils import (
    UPLOADS_DIR,
    extract_text_paragraphs,
    resolve_source_file,
)
from app.services.security import (
    decrypt_file_bytes,
    encrypt_file_bytes,
    validate_upload_file,
)


class DocumentAndCaseService(BaseWorkspaceService):
    """Case details, nested folders, encrypted uploads/downloads, preview, search, and source replacement."""

    def get_case_detail(
        self, user_id: Optional[str], case_id: str, authorization: Optional[str] = None
    ) -> CaseDetailOut:
        _, case, membership = self._require_case_access(
            user_id, case_id, authorization=authorization
        )

        members_stmt = (
            select(CaseMembership, User)
            .join(User, User.id == CaseMembership.user_id)
            .where(CaseMembership.case_id == case_id)
            .order_by(User.id)
        )
        members = [
            CaseMemberOut(
                user_id=u.id,
                full_name=u.full_name,
                email=u.email,
                role=cm.role,
                invitation_status=cm.invitation_status,
            )
            for cm, u in self.db.execute(members_stmt).all()
        ]

        folders = [
            FolderOut(
                id=f.id,
                case_id=f.case_id,
                parent_folder_id=f.parent_folder_id,
                name=f.name,
            )
            for f in self.db.scalars(
                select(Folder).where(Folder.case_id == case_id).order_by(Folder.name)
            ).all()
        ]

        docs_stmt = (
            select(Document)
            .options(selectinload(Document.versions))
            .where(Document.case_id == case_id)
            .order_by(Document.id)
        )
        documents = [self._to_doc_out(d) for d in self.db.scalars(docs_stmt).all()]

        branches = [
            BranchOut(
                id=b.id,
                case_id=b.case_id,
                document_id=b.document_id,
                name=b.name,
                is_default=b.is_default,
                head_revision_id=b.head_revision_id,
            )
            for b in self.db.scalars(
                select(Branch)
                .where(Branch.case_id == case_id)
                .order_by(Branch.is_default.desc(), Branch.name)
            ).all()
        ]

        review_requests = [
            ReviewRequestOut(
                id=r.id,
                case_id=r.case_id,
                title=r.title,
                status=r.status,
                source_branch_id=r.source_branch_id,
                target_branch_id=r.target_branch_id,
            )
            for r in self.db.scalars(
                select(ReviewRequest).where(ReviewRequest.case_id == case_id).order_by(ReviewRequest.id)
            ).all()
        ]

        recent_activity = [
            ActivityEventOut(
                id=ev.id,
                case_id=ev.case_id,
                actor_user_id=ev.actor_user_id,
                event_type=ev.event_type,
                summary=ev.summary,
                created_at=ev.created_at,
            )
            for ev in self.db.scalars(
                select(ActivityEvent)
                .where(ActivityEvent.case_id == case_id)
                .order_by(ActivityEvent.created_at.desc())
                .limit(25)
            ).all()
        ]

        return CaseDetailOut(
            case=CaseSummaryOut(
                id=case.id,
                firm_id=case.firm_id,
                firm_name=case.firm.name,
                client_id=case.client_id,
                client_name=case.client.name,
                title=case.title,
                status=case.status,
                is_restricted=case.is_restricted,
                user_role=membership.role,
                context_instruction=case.context_instruction,
            ),
            members=members,
            folders=folders,
            documents=documents,
            branches=branches,
            review_requests=review_requests,
            recent_activity=recent_activity,
        )

    def create_folder(
        self,
        user_id: Optional[str],
        case_id: str,
        payload: FolderCreateIn,
        authorization: Optional[str] = None,
    ) -> FolderOut:
        actor, case, _ = self._require_case_access(
            user_id, case_id, {"partner", "editor"}, authorization=authorization
        )
        if payload.parent_folder_id:
            parent = self.db.scalar(
                select(Folder).where(
                    Folder.id == payload.parent_folder_id, Folder.case_id == case_id
                )
            )
            if not parent:
                raise HTTPException(status_code=404, detail="Parent folder not found in this case.")

        folder = Folder(
            id=new_id("FLD"),
            case_id=case_id,
            parent_folder_id=payload.parent_folder_id,
            name=payload.name.strip(),
        )
        self.db.add(folder)
        self._log_event(
            firm_id=case.firm_id,
            case_id=case_id,
            actor_user_id=actor.id,
            event_type="folder_created",
            summary=f"Created folder '{folder.name}'.",
        )
        self.db.commit()
        return FolderOut(
            id=folder.id,
            case_id=folder.case_id,
            parent_folder_id=folder.parent_folder_id,
            name=folder.name,
        )

    def update_folder(
        self,
        user_id: Optional[str],
        folder_id: str,
        payload: FolderUpdateIn,
        authorization: Optional[str] = None,
    ) -> FolderOut:
        folder = self.db.get(Folder, folder_id)
        if not folder:
            raise HTTPException(status_code=403, detail="Access denied or folder unavailable.")
        actor, case, _ = self._require_case_access(
            user_id, folder.case_id, {"partner", "editor"}, authorization=authorization
        )
        if payload.name is not None:
            folder.name = payload.name.strip()
        if payload.parent_folder_id is not None:
            if payload.parent_folder_id == "":
                folder.parent_folder_id = None
            else:
                if payload.parent_folder_id == folder.id:
                    raise HTTPException(status_code=400, detail="Folder cannot be its own parent.")
                parent = self.db.scalar(
                    select(Folder).where(
                        Folder.id == payload.parent_folder_id, Folder.case_id == folder.case_id
                    )
                )
                if not parent:
                    raise HTTPException(status_code=404, detail="Target parent folder not found in case.")
                folder.parent_folder_id = parent.id

        self._log_event(
            firm_id=case.firm_id,
            case_id=case.id,
            actor_user_id=actor.id,
            event_type="folder_updated",
            summary=f"Updated folder '{folder.name}'.",
        )
        self.db.commit()
        return FolderOut(
            id=folder.id,
            case_id=folder.case_id,
            parent_folder_id=folder.parent_folder_id,
            name=folder.name,
        )

    def get_document(
        self, user_id: Optional[str], document_id: str, authorization: Optional[str] = None
    ) -> DocumentOut:
        doc = self.db.scalar(
            select(Document).options(selectinload(Document.versions)).where(Document.id == document_id)
        )
        if not doc:
            raise HTTPException(status_code=403, detail="Access denied or document unavailable.")
        self._require_case_access(user_id, doc.case_id, authorization=authorization)
        return self._to_doc_out(doc)

    def _read_version_bytes(self, ver: DocumentVersion) -> bytes:
        file_path = resolve_source_file(ver.source_path)
        if not file_path.exists():
            raise HTTPException(status_code=404, detail="Document version file missing on disk.")
        raw = file_path.read_bytes()
        if getattr(ver, "is_encrypted", False):
            return decrypt_file_bytes(raw)
        return raw

    async def upload_document(
        self,
        user_id: Optional[str],
        case_id: str,
        file: UploadFile,
        title: Optional[str] = None,
        folder_id: Optional[str] = None,
        authorization: Optional[str] = None,
    ) -> DocumentOut:
        actor, case, _ = self._require_case_access(
            user_id, case_id, {"partner", "editor"}, authorization=authorization
        )
        raw_name = Path(file.filename or "uploaded_document.txt").name
        content = await file.read()
        try:
            validate_upload_file(raw_name, file.content_type, content)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

        sha256 = hashlib.sha256(content).hexdigest()
        encrypted_bytes, key_id = encrypt_file_bytes(content)

        doc_id = new_id("DOC")
        source_id = new_id("SRC")
        dest_dir = UPLOADS_DIR / case_id
        dest_dir.mkdir(parents=True, exist_ok=True)
        stored_name = f"{doc_id}_{raw_name}.enc"
        dest_path = dest_dir / stored_name
        dest_path.write_bytes(encrypted_bytes)

        rel_path = str(dest_path.relative_to(ROOT_DIR)).replace("\\", "/")
        if folder_id:
            folder = self.db.scalar(
                select(Folder).where(Folder.id == folder_id, Folder.case_id == case_id)
            )
            if not folder:
                raise HTTPException(status_code=404, detail="Target folder not found in case.")
        else:
            root_folder = self.db.scalar(
                select(Folder).where(Folder.case_id == case_id).order_by(Folder.id)
            )
            folder_id = root_folder.id if root_folder else None

        doc = Document(
            id=doc_id,
            case_id=case_id,
            folder_id=folder_id,
            source_id=source_id,
            title=(title or Path(raw_name).stem.replace("_", " ").title()).strip(),
            file_name=raw_name,
            mime_type=file.content_type or "application/octet-stream",
            current_version_number=1,
        )
        self.db.add(doc)
        self.db.flush()

        ver = DocumentVersion(
            id=f"VER-{doc_id}-V1",
            document_id=doc_id,
            version_number=1,
            source_path=rel_path,
            sha256=sha256,
            status="uploaded_encrypted",
            is_encrypted=True,
            encryption_key_id=key_id,
        )
        self.db.add(ver)
        self._log_event(
            firm_id=case.firm_id,
            case_id=case_id,
            actor_user_id=actor.id,
            event_type="document_uploaded",
            summary=f"Uploaded encrypted file '{raw_name}' into case {case_id}.",
        )
        self.db.commit()
        return self.get_document(actor.id, doc_id)

    def preview_document(
        self,
        user_id: Optional[str],
        document_id: str,
        version_number: Optional[int] = None,
        authorization: Optional[str] = None,
    ) -> DocumentPreviewOut:
        doc = self.db.scalar(
            select(Document).options(selectinload(Document.versions)).where(Document.id == document_id)
        )
        if not doc:
            raise HTTPException(status_code=403, detail="Access denied or document unavailable.")
        self._require_case_access(user_id, doc.case_id, authorization=authorization)

        target_ver = None
        if version_number is not None:
            target_ver = next((v for v in doc.versions if v.version_number == version_number), None)
        if not target_ver:
            active_vers = [v for v in doc.versions if v.status != "pending_replacement_check"]
            target_ver = max(active_vers or doc.versions, key=lambda v: v.version_number, default=None)

        if not target_ver:
            return DocumentPreviewOut(
                document_id=doc.id,
                title=doc.title,
                file_name=doc.file_name,
                mime_type=doc.mime_type,
                version_number=doc.current_version_number,
                paragraphs=["No document version found."],
            )

        if getattr(target_ver, "is_encrypted", False):
            raw = self._read_version_bytes(target_ver)
            import tempfile
            suffix = Path(doc.file_name).suffix or ".txt"
            tmp_path: Optional[Path] = None
            try:
                with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
                    tmp.write(raw)
                    tmp_path = Path(tmp.name)
                paragraphs = extract_text_paragraphs(tmp_path)
            finally:
                if tmp_path and tmp_path.exists():
                    tmp_path.unlink(missing_ok=True)
        else:
            paragraphs = extract_text_paragraphs(resolve_source_file(target_ver.source_path))

        return DocumentPreviewOut(
            document_id=doc.id,
            title=doc.title,
            file_name=doc.file_name,
            mime_type=doc.mime_type,
            version_number=target_ver.version_number,
            paragraphs=paragraphs,
        )

    def get_document_bytes(
        self,
        user_id: Optional[str],
        document_id: str,
        version_number: Optional[int] = None,
        authorization: Optional[str] = None,
    ) -> tuple[bytes, str, str]:
        doc = self.db.scalar(
            select(Document).options(selectinload(Document.versions)).where(Document.id == document_id)
        )
        if not doc:
            raise HTTPException(status_code=403, detail="Access denied or document unavailable.")
        self._require_case_access(user_id, doc.case_id, authorization=authorization)

        target_ver = None
        if version_number is not None:
            target_ver = next((v for v in doc.versions if v.version_number == version_number), None)
        if not target_ver:
            active_vers = [v for v in doc.versions if v.status != "pending_replacement_check"]
            target_ver = max(active_vers or doc.versions, key=lambda v: v.version_number, default=None)

        if not target_ver:
            raise HTTPException(status_code=404, detail="No version available.")
        content = self._read_version_bytes(target_ver)
        return content, doc.file_name, doc.mime_type

    def update_document(
        self,
        user_id: Optional[str],
        document_id: str,
        payload: DocumentUpdateIn,
        authorization: Optional[str] = None,
    ) -> DocumentOut:
        doc = self.db.scalar(
            select(Document).options(selectinload(Document.versions)).where(Document.id == document_id)
        )
        if not doc:
            raise HTTPException(status_code=403, detail="Access denied or document unavailable.")
        actor, case, _ = self._require_case_access(
            user_id, doc.case_id, {"partner", "editor"}, authorization=authorization
        )

        changes: list[str] = []
        if payload.title is not None:
            doc.title = payload.title.strip()
            changes.append(f"title='{doc.title}'")
        if payload.file_name is not None:
            doc.file_name = payload.file_name.strip()
            changes.append(f"file_name='{doc.file_name}'")
        if "folder_id" in payload.model_fields_set:
            if not payload.folder_id:
                doc.folder_id = None
                changes.append("folder='Root'")
            else:
                folder = self.db.scalar(
                    select(Folder).where(Folder.id == payload.folder_id, Folder.case_id == doc.case_id)
                )
                if not folder:
                    raise HTTPException(status_code=404, detail="Target folder not found in case.")
                doc.folder_id = folder.id
                changes.append(f"folder='{folder.name}'")

        self._log_event(
            firm_id=case.firm_id,
            case_id=case.id,
            actor_user_id=actor.id,
            event_type="document_updated",
            summary=f"Updated document '{doc.title}' ({', '.join(changes) or 'metadata'}).",
        )
        self.db.commit()
        return self.get_document(actor.id, doc.id)

    def activate_replacement_version(
        self,
        user_id: Optional[str],
        document_id: str,
        version_number: int = 2,
        authorization: Optional[str] = None,
    ) -> DocumentOut:
        """Activate a pending source replacement (e.g., V2) while keeping V1 immutable and archived."""
        doc = self.db.scalar(
            select(Document).options(selectinload(Document.versions)).where(Document.id == document_id)
        )
        if not doc:
            raise HTTPException(status_code=403, detail="Access denied or document unavailable.")
        actor, case, _ = self._require_case_access(
            user_id, doc.case_id, {"partner", "editor"}, authorization=authorization
        )
        target_ver = next((v for v in doc.versions if v.version_number == version_number), None)
        if not target_ver:
            raise HTTPException(status_code=404, detail=f"Version {version_number} not found.")

        for v in doc.versions:
            if v.version_number < version_number:
                v.is_archived = True
                if v.status == "imported_metadata":
                    v.status = "archived_older_version"
        target_ver.status = "active_source"
        doc.current_version_number = target_ver.version_number
        doc.file_name = Path(target_ver.source_path).name

        self._log_event(
            firm_id=case.firm_id,
            case_id=case.id,
            actor_user_id=actor.id,
            event_type="source_version_activated",
            summary=f"Activated replacement source v{version_number} for '{doc.title}' (v1 preserved).",
        )
        self.db.commit()
        return self.get_document(actor.id, doc.id)

    def search_workspace(
        self,
        user_id: Optional[str],
        query: str,
        case_id: Optional[str] = None,
        authorization: Optional[str] = None,
    ) -> SearchResultsOut:
        """Case-scoped server-side search. Never leaks unauthorized cases or private filenames."""
        user = self.resolve_user(user_id=user_id, authorization=authorization)
        q = query.strip().lower()
        if not q:
            return SearchResultsOut(query=query, case_id=case_id, results=[])

        if case_id:
            self._require_case_access(user.id, case_id)
            allowed_case_ids = [case_id]
        else:
            stmt = (
                select(Case.id)
                .join(CaseMembership, CaseMembership.case_id == Case.id)
                .where(
                    CaseMembership.user_id == user.id,
                    CaseMembership.invitation_status == "accepted",
                    Case.firm_id == user.firm_id,
                )
            )
            allowed_case_ids = list(self.db.scalars(stmt).all())

        if not allowed_case_ids:
            return SearchResultsOut(query=query, case_id=case_id, results=[])

        cases = {
            c.id: c
            for c in self.db.scalars(select(Case).where(Case.id.in_(allowed_case_ids))).all()
        }
        results: list[SearchResultItemOut] = []

        for cid, c in cases.items():
            if q in c.title.lower() or q in c.id.lower():
                results.append(
                    SearchResultItemOut(
                        result_type="case",
                        case_id=cid,
                        case_title=c.title,
                        title=c.title,
                        snippet=f"Case {cid} ({c.status})",
                        link=f"/documents?case={cid}",
                    )
                )

        docs = self.db.scalars(
            select(Document)
            .options(selectinload(Document.versions))
            .where(Document.case_id.in_(allowed_case_ids))
        ).all()

        for d in docs:
            c_title = cases[d.case_id].title
            if q in d.title.lower() or q in d.file_name.lower():
                results.append(
                    SearchResultItemOut(
                        result_type="document",
                        case_id=d.case_id,
                        case_title=c_title,
                        document_id=d.id,
                        title=d.title,
                        snippet=f"File: {d.file_name} (v{d.current_version_number})",
                        link=f"/documents/{d.id}",
                    )
                )
            elif d.versions:
                latest = max(d.versions, key=lambda v: v.version_number)
                try:
                    raw = self._read_version_bytes(latest)
                    if not getattr(latest, "is_encrypted", False):
                        paras = extract_text_paragraphs(resolve_source_file(latest.source_path))
                    else:
                        import tempfile
                        suffix = Path(d.file_name).suffix or ".txt"
                        tmp_path: Optional[Path] = None
                        try:
                            with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
                                tmp.write(raw)
                                tmp_path = Path(tmp.name)
                            paras = extract_text_paragraphs(tmp_path)
                        finally:
                            if tmp_path and tmp_path.exists():
                                tmp_path.unlink(missing_ok=True)
                    for p in paras:
                        if q in p.lower():
                            results.append(
                                SearchResultItemOut(
                                    result_type="clause",
                                    case_id=d.case_id,
                                    case_title=c_title,
                                    document_id=d.id,
                                    title=d.title,
                                    snippet=p[:180],
                                    link=f"/documents/{d.id}",
                                )
                            )
                            break
                except Exception:
                    pass

        return SearchResultsOut(query=query, case_id=case_id, results=results[:50])
