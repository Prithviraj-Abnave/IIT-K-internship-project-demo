from typing import Optional

from fastapi import APIRouter, Depends, Header
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.workspace import (
    AIActionIn,
    AIRequestCreateIn,
    AIRequestOut,
    AIStateOut,
    CaseContextCreateIn,
    CaseContextOut,
    CaseContextUpdateIn,
    CaseContextUpdateItemIn,
    CaseSummaryOut,
)
from app.services.workspace_service import WorkspaceService

router = APIRouter()


@router.get("/cases/{case_id}/ai", response_model=AIStateOut, tags=["ai"])
def get_ai_state(
    case_id: str,
    x_demo_user_id: Optional[str] = Header(default=None, alias="X-Demo-User-Id"),
    authorization: Optional[str] = Header(default=None, alias="Authorization"),
    db: Session = Depends(get_db),
) -> AIStateOut:
    return WorkspaceService(db).get_ai_state(x_demo_user_id, case_id, authorization=authorization)


@router.patch("/cases/{case_id}/context", response_model=CaseSummaryOut, tags=["ai"])
def update_case_context(
    case_id: str,
    payload: CaseContextUpdateIn,
    x_demo_user_id: Optional[str] = Header(default=None, alias="X-Demo-User-Id"),
    authorization: Optional[str] = Header(default=None, alias="Authorization"),
    db: Session = Depends(get_db),
) -> CaseSummaryOut:
    return WorkspaceService(db).update_case_context_instruction(
        x_demo_user_id, case_id, payload.context_instruction, authorization=authorization
    )


@router.post("/cases/{case_id}/contexts", response_model=CaseContextOut, tags=["ai"])
def create_case_context(
    case_id: str,
    payload: CaseContextCreateIn,
    x_demo_user_id: Optional[str] = Header(default=None, alias="X-Demo-User-Id"),
    authorization: Optional[str] = Header(default=None, alias="Authorization"),
    db: Session = Depends(get_db),
) -> CaseContextOut:
    return WorkspaceService(db).create_case_context(
        x_demo_user_id, case_id, payload, authorization=authorization
    )


@router.patch("/contexts/{context_id}", response_model=CaseContextOut, tags=["ai"])
def update_case_context_item(
    context_id: str,
    payload: CaseContextUpdateItemIn,
    x_demo_user_id: Optional[str] = Header(default=None, alias="X-Demo-User-Id"),
    authorization: Optional[str] = Header(default=None, alias="Authorization"),
    db: Session = Depends(get_db),
) -> CaseContextOut:
    return WorkspaceService(db).update_case_context_item(
        x_demo_user_id, context_id, payload, authorization=authorization
    )


@router.post("/ai/rewrite", response_model=AIRequestOut, tags=["ai"])
def create_ai_request(
    payload: AIRequestCreateIn,
    x_demo_user_id: Optional[str] = Header(default=None, alias="X-Demo-User-Id"),
    authorization: Optional[str] = Header(default=None, alias="Authorization"),
    db: Session = Depends(get_db),
) -> AIRequestOut:
    return WorkspaceService(db).create_ai_request(
        x_demo_user_id, payload, authorization=authorization
    )


@router.post("/ai/{ai_request_id}/action", response_model=AIRequestOut, tags=["ai"])
def handle_ai_action(
    ai_request_id: str,
    payload: AIActionIn,
    x_demo_user_id: Optional[str] = Header(default=None, alias="X-Demo-User-Id"),
    authorization: Optional[str] = Header(default=None, alias="Authorization"),
    db: Session = Depends(get_db),
) -> AIRequestOut:
    return WorkspaceService(db).handle_ai_action(
        x_demo_user_id, ai_request_id, payload, authorization=authorization
    )
