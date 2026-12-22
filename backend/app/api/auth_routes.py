from typing import Optional

from fastapi import APIRouter, Depends, Header
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.workspace import (
    AuthLoginIn,
    AuthSessionOut,
    CaseCreateIn,
    CaseMemberOut,
    CaseMemberUpsertIn,
    CaseSummaryOut,
    CurrentIdentityOut,
    DemoUserOut,
    FirmMembershipOut,
    FirmOut,
    InvitationCreateIn,
    InvitationOut,
    RoleUpdateIn,
)
from app.services.workspace_service import WorkspaceService

router = APIRouter()


@router.post("/auth/login", response_model=AuthSessionOut, tags=["auth"])
def login(payload: AuthLoginIn, db: Session = Depends(get_db)) -> AuthSessionOut:
    return WorkspaceService(db).login(payload)


@router.post("/auth/logout", tags=["auth"])
def logout(
    authorization: Optional[str] = Header(default=None, alias="Authorization"),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    return WorkspaceService(db).logout(authorization)


@router.get("/demo/users", response_model=list[DemoUserOut], tags=["demo"])
def list_demo_users(db: Session = Depends(get_db)) -> list[DemoUserOut]:
    return WorkspaceService(db).list_demo_users()


@router.get("/me", response_model=CurrentIdentityOut, tags=["identity"])
def get_me(
    x_demo_user_id: Optional[str] = Header(default=None, alias="X-Demo-User-Id"),
    authorization: Optional[str] = Header(default=None, alias="Authorization"),
    db: Session = Depends(get_db),
) -> CurrentIdentityOut:
    return WorkspaceService(db).get_current_identity(x_demo_user_id, authorization=authorization)


@router.get("/firms", response_model=list[FirmOut], tags=["firms"])
def list_firms(
    x_demo_user_id: Optional[str] = Header(default=None, alias="X-Demo-User-Id"),
    authorization: Optional[str] = Header(default=None, alias="Authorization"),
    db: Session = Depends(get_db),
) -> list[FirmOut]:
    return WorkspaceService(db).list_firms_for_user(x_demo_user_id, authorization=authorization)


@router.post("/firms/{firm_id}/invitations", response_model=InvitationOut, tags=["firms"])
def create_invitation(
    firm_id: str,
    payload: InvitationCreateIn,
    x_demo_user_id: Optional[str] = Header(default=None, alias="X-Demo-User-Id"),
    authorization: Optional[str] = Header(default=None, alias="Authorization"),
    db: Session = Depends(get_db),
) -> InvitationOut:
    return WorkspaceService(db).create_invitation(
        x_demo_user_id, firm_id, payload, authorization=authorization
    )


@router.post("/invitations/{token}/accept", response_model=DemoUserOut, tags=["firms"])
def accept_invitation(token: str, db: Session = Depends(get_db)) -> DemoUserOut:
    return WorkspaceService(db).accept_invitation(token)


@router.post("/firms/{firm_id}/cases", response_model=CaseSummaryOut, tags=["firms"])
def create_case(
    firm_id: str,
    payload: CaseCreateIn,
    x_demo_user_id: Optional[str] = Header(default=None, alias="X-Demo-User-Id"),
    authorization: Optional[str] = Header(default=None, alias="Authorization"),
    db: Session = Depends(get_db),
) -> CaseSummaryOut:
    return WorkspaceService(db).create_case(
        x_demo_user_id, firm_id, payload, authorization=authorization
    )


@router.patch("/firms/{firm_id}/members/{target_user_id}", response_model=FirmMembershipOut, tags=["firms"])
def update_firm_member_role(
    firm_id: str,
    target_user_id: str,
    payload: RoleUpdateIn,
    x_demo_user_id: Optional[str] = Header(default=None, alias="X-Demo-User-Id"),
    authorization: Optional[str] = Header(default=None, alias="Authorization"),
    db: Session = Depends(get_db),
) -> FirmMembershipOut:
    return WorkspaceService(db).update_firm_member_role(
        x_demo_user_id, firm_id, target_user_id, payload, authorization=authorization
    )


@router.get("/cases", response_model=list[CaseSummaryOut], tags=["cases"])
def list_cases(
    x_demo_user_id: Optional[str] = Header(default=None, alias="X-Demo-User-Id"),
    authorization: Optional[str] = Header(default=None, alias="Authorization"),
    db: Session = Depends(get_db),
) -> list[CaseSummaryOut]:
    return WorkspaceService(db).list_accessible_cases(x_demo_user_id, authorization=authorization)


@router.post("/cases/{case_id}/members", response_model=CaseMemberOut, tags=["cases"])
async def upsert_case_member(
    case_id: str,
    payload: CaseMemberUpsertIn,
    x_demo_user_id: Optional[str] = Header(default=None, alias="X-Demo-User-Id"),
    authorization: Optional[str] = Header(default=None, alias="Authorization"),
    db: Session = Depends(get_db),
) -> CaseMemberOut:
    return await WorkspaceService(db).upsert_case_member(
        x_demo_user_id, case_id, payload, authorization=authorization
    )
