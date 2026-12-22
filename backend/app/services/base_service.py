from datetime import datetime, timezone
from typing import Optional
import uuid

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.config import settings
from app.models.workspace import (
    ActivityEvent,
    Branch,
    Case,
    CaseMembership,
    Document,
    DocumentVersion,
    Firm,
    FirmMembership,
    Revision,
    User,
    UserSession,
)
from app.schemas.workspace import (
    ClauseItem,
    CurrentIdentityOut,
    DemoUserOut,
    DocumentOut,
    DocumentVersionOut,
)
from app.services.document_utils import build_clauses_from_file, parse_content_json, resolve_source_file
from app.services.security import hash_session_token


def new_id(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:10].upper()}"


def clauses_from_revision(rev: Optional[Revision]) -> list[ClauseItem]:
    if not rev or not rev.content_json:
        return []
    return [ClauseItem(**item) for item in parse_content_json(rev.content_json)]


def clauses_to_dicts(clauses: list[ClauseItem]) -> list[dict]:
    return [c.model_dump() for c in clauses]


class BaseWorkspaceService:
    """Shared identity, session, permission, and helper methods for all domain services."""

    def __init__(self, db: Session):
        self.db = db

    def list_demo_users(self) -> list[DemoUserOut]:
        stmt = (
            select(User, FirmMembership, Firm)
            .join(FirmMembership, FirmMembership.user_id == User.id)
            .join(Firm, Firm.id == FirmMembership.firm_id)
            .where(User.is_active.is_(True))
            .order_by(Firm.id, User.id)
        )
        rows = self.db.execute(stmt).all()
        return [
            DemoUserOut(
                id=user.id,
                email=user.email,
                full_name=user.full_name,
                firm_id=firm.id,
                firm_name=firm.name,
                firm_role=membership.role,
                demo_password_label=user.demo_password_label,
            )
            for user, membership, firm in rows
        ]

    def resolve_user(
        self,
        user_id: Optional[str] = None,
        authorization: Optional[str] = None,
    ) -> DemoUserOut:
        """Resolve authenticated user from Bearer session token or X-Demo-User-Id header."""
        resolved_user_id: Optional[str] = None

        if authorization and authorization.lower().startswith("bearer "):
            raw_token = authorization.split(" ", 1)[1].strip()
            token_hash = hash_session_token(raw_token)
            now = datetime.now(timezone.utc)
            sess = self.db.scalar(
                select(UserSession).where(UserSession.token_hash == token_hash)
            )
            if not sess or sess.revoked_at is not None or sess.expires_at < now:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Session token is invalid, expired, or revoked. Please log in again.",
                )
            resolved_user_id = sess.user_id
        elif user_id and settings.demo_auth_enabled:
            resolved_user_id = user_id
        else:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication required. Provide a Bearer token or select a demo user.",
            )

        stmt = (
            select(User, FirmMembership, Firm)
            .join(FirmMembership, FirmMembership.user_id == User.id)
            .join(Firm, Firm.id == FirmMembership.firm_id)
            .where(User.id == resolved_user_id, User.is_active.is_(True))
        )
        row = self.db.execute(stmt).first()
        if not row:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Unknown or inactive user.",
            )
        user, membership, firm = row
        return DemoUserOut(
            id=user.id,
            email=user.email,
            full_name=user.full_name,
            firm_id=firm.id,
            firm_name=firm.name,
            firm_role=membership.role,
            demo_password_label=user.demo_password_label,
        )

    # Backward-compatible alias
    def resolve_demo_user(
        self, user_id: Optional[str], authorization: Optional[str] = None
    ) -> DemoUserOut:
        return self.resolve_user(user_id=user_id, authorization=authorization)

    def _require_firm_partner(
        self, user_id: Optional[str], firm_id: str, authorization: Optional[str] = None
    ) -> DemoUserOut:
        user = self.resolve_user(user_id=user_id, authorization=authorization)
        if user.firm_id != firm_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied: user does not belong to this firm.",
            )
        if user.firm_role != "partner":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Partner role required. Current role is '{user.firm_role}'.",
            )
        return user

    def _require_case_access(
        self,
        user_id: Optional[str],
        case_id: str,
        allowed_roles: Optional[set[str]] = None,
        authorization: Optional[str] = None,
    ) -> tuple[DemoUserOut, Case, CaseMembership]:
        user = self.resolve_user(user_id=user_id, authorization=authorization)
        case = self.db.scalar(
            select(Case)
            .options(selectinload(Case.firm), selectinload(Case.client))
            .where(Case.id == case_id)
        )
        if not case:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied or case unavailable.",
            )

        membership = self.db.scalar(
            select(CaseMembership).where(
                CaseMembership.case_id == case_id,
                CaseMembership.user_id == user.id,
                CaseMembership.invitation_status == "accepted",
            )
        )
        if case.firm_id != user.firm_id or not membership:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied: you do not have permission to access this case.",
            )
        if allowed_roles is not None and membership.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=(
                    f"Action requires one of {sorted(allowed_roles)}, "
                    f"but current role is '{membership.role}'."
                ),
            )
        return user, case, membership

    def _log_event(
        self,
        firm_id: str,
        case_id: Optional[str],
        actor_user_id: Optional[str],
        event_type: str,
        summary: str,
        request_id: Optional[str] = None,
    ) -> None:
        self.db.add(
            ActivityEvent(
                firm_id=firm_id,
                case_id=case_id,
                actor_user_id=actor_user_id,
                event_type=event_type,
                summary=summary[:512],
                request_id=request_id,
            )
        )

    def _user_names_map(self) -> dict[str, str]:
        return {u.id: u.full_name for u in self.db.scalars(select(User)).all()}

    def _to_doc_out(self, doc: Document) -> DocumentOut:
        return DocumentOut(
            id=doc.id,
            case_id=doc.case_id,
            folder_id=doc.folder_id,
            source_id=doc.source_id,
            title=doc.title,
            file_name=doc.file_name,
            mime_type=doc.mime_type,
            current_version_number=doc.current_version_number,
            versions=[
                DocumentVersionOut(
                    id=v.id,
                    version_number=v.version_number,
                    source_path=v.source_path,
                    sha256=v.sha256,
                    status=v.status,
                    is_encrypted=getattr(v, "is_encrypted", False),
                    is_archived=getattr(v, "is_archived", False),
                    created_at=v.created_at,
                )
                for v in sorted(doc.versions, key=lambda ver: ver.version_number)
            ],
        )

    def _get_case_branches(self, case_id: str) -> list[Branch]:
        return list(
            self.db.scalars(
                select(Branch)
                .where(Branch.case_id == case_id)
                .order_by(Branch.is_default.desc(), Branch.name)
            ).all()
        )

    def _resolve_branch_clauses(self, case_id: str, branch: Branch) -> list[ClauseItem]:
        if branch.head_revision_id:
            rev = self.db.get(Revision, branch.head_revision_id)
            clauses = clauses_from_revision(rev)
            if clauses:
                return clauses

        doc = self.db.scalar(
            select(Document)
            .options(selectinload(Document.versions))
            .where(Document.case_id == case_id)
            .order_by(Document.id)
        )
        if doc and doc.versions:
            latest = max(doc.versions, key=lambda v: v.version_number)
            raw_clauses = build_clauses_from_file(resolve_source_file(latest.source_path), latest.source_path)
            return [ClauseItem(**c) for c in raw_clauses]
        return []
