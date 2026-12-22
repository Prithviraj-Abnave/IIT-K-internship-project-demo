from datetime import datetime, timedelta, timezone
import secrets
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.models.workspace import (
    Branch,
    Case,
    CaseMembership,
    Client,
    Firm,
    FirmMembership,
    Folder,
    Invitation,
    Revision,
    User,
    UserSession,
)
from app.schemas.workspace import (
    AuthLoginIn,
    AuthSessionOut,
    CaseCreateIn,
    CaseMemberOut,
    CaseMemberUpsertIn,
    CaseSummaryOut,
    ClientOut,
    CurrentIdentityOut,
    DemoUserOut,
    FirmMembershipOut,
    FirmOut,
    InvitationCreateIn,
    InvitationOut,
    RoleUpdateIn,
)
from app.services.base_service import BaseWorkspaceService, new_id
from app.services.document_utils import dump_content_json
from app.services.presence import presence_hub
from app.services.security import (
    hash_password,
    hash_session_token,
    session_expiry,
    verify_password,
)


class AuthAndFirmService(BaseWorkspaceService):
    """Authentication, sessions, firms, cases, invitations, and membership management."""

    def login(self, payload: AuthLoginIn) -> AuthSessionOut:
        email = payload.email.strip().lower()
        user = self.db.scalar(select(User).where(User.email == email, User.is_active.is_(True)))
        if not user:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password.")

        valid = False
        if user.password_hash:
            valid = verify_password(payload.password, user.password_hash)
        elif payload.password == user.demo_password_label:
            valid = True

        if not valid:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password.")

        raw_token = secrets.token_urlsafe(32)
        expires = session_expiry(hours=24)
        sess = UserSession(
            id=new_id("SES"),
            user_id=user.id,
            token_hash=hash_session_token(raw_token),
            expires_at=expires,
        )
        self.db.add(sess)
        self.db.commit()

        user_out = self.resolve_user(user_id=user.id)
        cases = self.list_accessible_cases(user.id)
        return AuthSessionOut(
            access_token=raw_token,
            expires_at=expires,
            user=user_out,
            accessible_cases=cases,
        )

    def logout(self, authorization: Optional[str]) -> dict[str, str]:
        if authorization and authorization.lower().startswith("bearer "):
            raw_token = authorization.split(" ", 1)[1].strip()
            token_hash = hash_session_token(raw_token)
            sess = self.db.scalar(select(UserSession).where(UserSession.token_hash == token_hash))
            if sess and sess.revoked_at is None:
                sess.revoked_at = datetime.now(timezone.utc)
                self.db.commit()
        return {"status": "logged_out"}

    def get_current_identity(
        self, user_id: Optional[str], authorization: Optional[str] = None
    ) -> CurrentIdentityOut:
        user = self.resolve_user(user_id=user_id, authorization=authorization)
        cases = self.list_accessible_cases(user.id)
        return CurrentIdentityOut(
            user=user,
            accessible_cases=cases,
            auth_mode_notice=(
                "Authenticated session / local demo identity. "
                "Firm and case memberships are enforced server-side on every request."
            ),
        )

    def list_accessible_cases(
        self, user_id: Optional[str], authorization: Optional[str] = None
    ) -> list[CaseSummaryOut]:
        user = self.resolve_user(user_id=user_id, authorization=authorization)
        stmt = (
            select(Case, CaseMembership, Firm)
            .join(CaseMembership, CaseMembership.case_id == Case.id)
            .join(Firm, Firm.id == Case.firm_id)
            .options(selectinload(Case.client))
            .where(
                CaseMembership.user_id == user.id,
                CaseMembership.invitation_status == "accepted",
                Case.firm_id == user.firm_id,
            )
            .order_by(Case.id)
        )
        rows = self.db.execute(stmt).all()
        return [
            CaseSummaryOut(
                id=case.id,
                firm_id=firm.id,
                firm_name=firm.name,
                client_id=case.client_id,
                client_name=case.client.name,
                title=case.title,
                status=case.status,
                is_restricted=case.is_restricted,
                user_role=membership.role,
                context_instruction=case.context_instruction,
            )
            for case, membership, firm in rows
        ]

    def list_firms_for_user(
        self, user_id: Optional[str], authorization: Optional[str] = None
    ) -> list[FirmOut]:
        user = self.resolve_user(user_id=user_id, authorization=authorization)
        firm = self.db.scalar(select(Firm).where(Firm.id == user.firm_id))
        if not firm:
            return []

        members_stmt = (
            select(FirmMembership, User)
            .join(User, User.id == FirmMembership.user_id)
            .where(FirmMembership.firm_id == firm.id)
            .order_by(User.id)
        )
        members = [
            FirmMembershipOut(
                user_id=u.id,
                full_name=u.full_name,
                email=u.email,
                role=m.role,
            )
            for m, u in self.db.execute(members_stmt).all()
        ]
        clients = [
            ClientOut(id=c.id, firm_id=c.firm_id, name=c.name)
            for c in self.db.scalars(
                select(Client).where(Client.firm_id == firm.id).order_by(Client.name)
            ).all()
        ]
        now = datetime.now(timezone.utc)
        invitations = []
        for inv in self.db.scalars(
            select(Invitation).where(Invitation.firm_id == firm.id).order_by(Invitation.created_at.desc())
        ).all():
            effective_status = inv.status
            if effective_status == "pending" and inv.expires_at < now:
                effective_status = "expired"
            invitations.append(
                InvitationOut(
                    id=inv.id,
                    firm_id=inv.firm_id,
                    case_id=inv.case_id,
                    email=inv.email,
                    full_name=inv.full_name,
                    role=inv.role,
                    token=inv.token,
                    expires_at=inv.expires_at,
                    accepted_at=inv.accepted_at,
                    status=effective_status,
                )
            )
        cases = self.list_accessible_cases(user.id)
        return [
            FirmOut(
                id=firm.id,
                name=firm.name,
                city=firm.city,
                members=members,
                cases=cases,
                clients=clients,
                invitations=invitations,
            )
        ]

    def create_invitation(
        self,
        user_id: Optional[str],
        firm_id: str,
        payload: InvitationCreateIn,
        authorization: Optional[str] = None,
    ) -> InvitationOut:
        actor = self._require_firm_partner(user_id, firm_id, authorization=authorization)
        if payload.case_id:
            self._require_case_access(actor.id, payload.case_id, {"partner"})

        expires_at = datetime.now(timezone.utc) + timedelta(hours=payload.expires_in_hours)
        inv = Invitation(
            id=new_id("INV"),
            firm_id=firm_id,
            case_id=payload.case_id,
            email=payload.email.strip().lower(),
            full_name=payload.full_name.strip(),
            role=payload.role,
            token=secrets.token_urlsafe(16),
            expires_at=expires_at,
            invited_by_user_id=actor.id,
            status="pending",
        )
        self.db.add(inv)
        self._log_event(
            firm_id=firm_id,
            case_id=payload.case_id,
            actor_user_id=actor.id,
            event_type="invitation_created",
            summary=f"Created single-use invitation for {inv.full_name} ({inv.email}) as {inv.role}.",
        )
        self.db.commit()
        self.db.refresh(inv)
        effective_status = "expired" if inv.expires_at < datetime.now(timezone.utc) else inv.status
        return InvitationOut(
            id=inv.id,
            firm_id=inv.firm_id,
            case_id=inv.case_id,
            email=inv.email,
            full_name=inv.full_name,
            role=inv.role,
            token=inv.token,
            expires_at=inv.expires_at,
            accepted_at=inv.accepted_at,
            status=effective_status,
        )

    def accept_invitation(self, token: str) -> DemoUserOut:
        inv = self.db.scalar(select(Invitation).where(Invitation.token == token))
        if not inv:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invitation token not found.")
        if inv.status == "accepted" or inv.accepted_at is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This single-use invitation has already been accepted.",
            )
        now = datetime.now(timezone.utc)
        if inv.expires_at < now:
            inv.status = "expired"
            self.db.commit()
            raise HTTPException(
                status_code=status.HTTP_410_GONE,
                detail="This invitation has expired.",
            )

        user = self.db.scalar(select(User).where(User.email == inv.email))
        if not user:
            demo_pw = f"demo-{inv.full_name.split()[0].lower()}-2026"
            user = User(
                id=new_id("USR"),
                email=inv.email,
                full_name=inv.full_name,
                demo_password_label=demo_pw,
                password_hash=hash_password(demo_pw),
                is_active=True,
            )
            self.db.add(user)
            self.db.flush()

        firm_mem = self.db.scalar(
            select(FirmMembership).where(
                FirmMembership.firm_id == inv.firm_id, FirmMembership.user_id == user.id
            )
        )
        if not firm_mem:
            self.db.add(FirmMembership(firm_id=inv.firm_id, user_id=user.id, role=inv.role))

        if inv.case_id:
            case_mem = self.db.scalar(
                select(CaseMembership).where(
                    CaseMembership.case_id == inv.case_id, CaseMembership.user_id == user.id
                )
            )
            if not case_mem:
                self.db.add(
                    CaseMembership(
                        case_id=inv.case_id,
                        user_id=user.id,
                        role=inv.role,
                        invitation_status="accepted",
                    )
                )
            else:
                case_mem.role = inv.role
                case_mem.invitation_status = "accepted"

        inv.status = "accepted"
        inv.accepted_at = now
        self._log_event(
            firm_id=inv.firm_id,
            case_id=inv.case_id,
            actor_user_id=user.id,
            event_type="invitation_accepted",
            summary=f"{user.full_name} accepted invitation as {inv.role}.",
        )
        self.db.commit()
        return self.resolve_user(user_id=user.id)

    def create_case(
        self,
        user_id: Optional[str],
        firm_id: str,
        payload: CaseCreateIn,
        authorization: Optional[str] = None,
    ) -> CaseSummaryOut:
        actor = self._require_firm_partner(user_id, firm_id, authorization=authorization)

        client: Optional[Client] = None
        if payload.client_id:
            client = self.db.scalar(
                select(Client).where(Client.id == payload.client_id, Client.firm_id == firm_id)
            )
            if not client:
                raise HTTPException(status_code=404, detail="Client not found in this firm.")
        elif payload.client_name and payload.client_name.strip():
            cname = payload.client_name.strip()
            client = self.db.scalar(
                select(Client).where(Client.firm_id == firm_id, Client.name == cname)
            )
            if not client:
                client = Client(id=new_id("CLIENT"), firm_id=firm_id, name=cname)
                self.db.add(client)
                self.db.flush()
        else:
            raise HTTPException(status_code=422, detail="Provide either client_id or client_name.")

        case_id = new_id("CASE")
        case = Case(
            id=case_id,
            firm_id=firm_id,
            client_id=client.id,
            title=payload.title.strip(),
            status="active",
            is_restricted=payload.is_restricted,
        )
        self.db.add(case)
        self.db.flush()

        self.db.add(
            CaseMembership(
                case_id=case_id,
                user_id=actor.id,
                role="partner",
                invitation_status="accepted",
            )
        )
        self.db.add(
            Folder(
                id=f"FLD-{case_id}-ROOT",
                case_id=case_id,
                parent_folder_id=None,
                name="Source & Working Files",
            )
        )
        main_branch = Branch(
            id=f"BR-{case_id}-MAIN",
            case_id=case_id,
            name="main",
            is_default=True,
        )
        self.db.add(main_branch)
        self.db.flush()

        initial_clauses = [
            {
                "id": "clause-1",
                "heading": f"1. Matter Overview — {case.title}",
                "text": f"Initial workspace draft created for client {client.name}. Upload source files or edit clauses directly.",
                "source_ref": "Workspace Initialization",
            }
        ]
        rev = Revision(
            id=f"REV-{case_id}-001",
            branch_id=main_branch.id,
            author_user_id=actor.id,
            summary="Initialized case workspace and main branch",
            content_json=dump_content_json(initial_clauses),
        )
        self.db.add(rev)
        self.db.flush()
        main_branch.head_revision_id = rev.id

        self._log_event(
            firm_id=firm_id,
            case_id=case_id,
            actor_user_id=actor.id,
            event_type="case_created",
            summary=f"Created case '{case.title}' ({case_id}) for client {client.name}.",
        )
        self.db.commit()

        return CaseSummaryOut(
            id=case.id,
            firm_id=firm_id,
            firm_name=actor.firm_name,
            client_id=client.id,
            client_name=client.name,
            title=case.title,
            status=case.status,
            is_restricted=case.is_restricted,
            user_role="partner",
            context_instruction=case.context_instruction,
        )

    def update_firm_member_role(
        self,
        actor_user_id: Optional[str],
        firm_id: str,
        target_user_id: str,
        payload: RoleUpdateIn,
        authorization: Optional[str] = None,
    ) -> FirmMembershipOut:
        actor = self._require_firm_partner(actor_user_id, firm_id, authorization=authorization)
        membership = self.db.scalar(
            select(FirmMembership).where(
                FirmMembership.firm_id == firm_id, FirmMembership.user_id == target_user_id
            )
        )
        if not membership:
            raise HTTPException(status_code=404, detail="Firm member not found.")
        target_user = self.db.get(User, target_user_id)
        if not target_user:
            raise HTTPException(status_code=404, detail="User not found.")

        membership.role = payload.role
        self._log_event(
            firm_id=firm_id,
            case_id=None,
            actor_user_id=actor.id,
            event_type="firm_role_changed",
            summary=f"Changed firm role for {target_user.full_name} to {payload.role}.",
        )
        self.db.commit()
        return FirmMembershipOut(
            user_id=target_user.id,
            full_name=target_user.full_name,
            email=target_user.email,
            role=membership.role,
        )

    async def upsert_case_member(
        self,
        actor_user_id: Optional[str],
        case_id: str,
        payload: CaseMemberUpsertIn,
        authorization: Optional[str] = None,
    ) -> CaseMemberOut:
        actor, case, _ = self._require_case_access(
            actor_user_id, case_id, {"partner"}, authorization=authorization
        )
        target_firm_mem = self.db.scalar(
            select(FirmMembership).where(
                FirmMembership.firm_id == case.firm_id, FirmMembership.user_id == payload.user_id
            )
        )
        if not target_firm_mem:
            raise HTTPException(
                status_code=400,
                detail="Target user does not belong to the firm owning this case.",
            )
        target_user = self.db.get(User, payload.user_id)
        if not target_user:
            raise HTTPException(status_code=404, detail="Target user not found.")

        cm = self.db.scalar(
            select(CaseMembership).where(
                CaseMembership.case_id == case_id, CaseMembership.user_id == payload.user_id
            )
        )
        if not cm:
            cm = CaseMembership(
                case_id=case_id,
                user_id=payload.user_id,
                role=payload.role,
                invitation_status=payload.invitation_status,
            )
            self.db.add(cm)
        else:
            cm.role = payload.role
            cm.invitation_status = payload.invitation_status

        self._log_event(
            firm_id=case.firm_id,
            case_id=case_id,
            actor_user_id=actor.id,
            event_type="case_membership_updated",
            summary=f"Updated {target_user.full_name} case access to {payload.role} ({payload.invitation_status}).",
        )
        self.db.commit()

        if payload.invitation_status == "revoked":
            await presence_hub.revoke_user(case_id, target_user.id)

        return CaseMemberOut(
            user_id=target_user.id,
            full_name=target_user.full_name,
            email=target_user.email,
            role=cm.role,
            invitation_status=cm.invitation_status,
        )
