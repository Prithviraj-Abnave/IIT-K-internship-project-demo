from typing import Optional

from fastapi import APIRouter, Depends, Header, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.workspace import (
    CommentCreateIn,
    CommentOut,
    CommentUpdateIn,
    EditorStateOut,
    FactCorrectionIn,
    FactReviewItem,
    RevisionCreateIn,
    RevisionOut,
)
from app.services.presence import presence_hub
from app.services.workspace_service import WorkspaceService

router = APIRouter()


@router.get("/cases/{case_id}/editor", response_model=EditorStateOut, tags=["editor"])
def get_editor_state(
    case_id: str,
    branch_id: Optional[str] = Query(default=None),
    document_id: Optional[str] = Query(default=None),
    x_demo_user_id: Optional[str] = Header(default=None, alias="X-Demo-User-Id"),
    authorization: Optional[str] = Header(default=None, alias="Authorization"),
    db: Session = Depends(get_db),
) -> EditorStateOut:
    return WorkspaceService(db).get_editor_state(
        x_demo_user_id, case_id, branch_id=branch_id, document_id=document_id, authorization=authorization
    )


@router.post("/cases/{case_id}/facts", response_model=list[FactReviewItem], tags=["editor"])
def save_fact_correction(
    case_id: str,
    payload: FactCorrectionIn,
    x_demo_user_id: Optional[str] = Header(default=None, alias="X-Demo-User-Id"),
    authorization: Optional[str] = Header(default=None, alias="Authorization"),
    db: Session = Depends(get_db),
) -> list[FactReviewItem]:
    return WorkspaceService(db).save_fact_correction(
        x_demo_user_id, case_id, payload, authorization=authorization
    )


@router.post("/documents/{document_id}/revisions", response_model=RevisionOut, tags=["editor"])
async def save_revision(
    document_id: str,
    payload: RevisionCreateIn,
    x_demo_user_id: Optional[str] = Header(default=None, alias="X-Demo-User-Id"),
    authorization: Optional[str] = Header(default=None, alias="Authorization"),
    db: Session = Depends(get_db),
) -> RevisionOut:
    svc = WorkspaceService(db)
    rev = svc.create_revision(x_demo_user_id, document_id, payload, authorization=authorization)
    doc = svc.get_document(x_demo_user_id, document_id, authorization=authorization)
    await presence_hub.broadcast_event(
        doc.case_id,
        {
            "type": "revision_saved",
            "document_id": document_id,
            "branch_id": rev.branch_id,
            "revision_id": rev.id,
        },
    )
    return rev


@router.get("/documents/{document_id}/export", tags=["editor"])
def export_document(
    document_id: str,
    branch_id: Optional[str] = Query(default=None),
    x_demo_user_id: Optional[str] = Header(default=None, alias="X-Demo-User-Id"),
    authorization: Optional[str] = Header(default=None, alias="Authorization"),
    db: Session = Depends(get_db),
) -> Response:
    content, filename = WorkspaceService(db).export_approved_document(
        x_demo_user_id, document_id, branch_id=branch_id, authorization=authorization
    )
    return Response(
        content=content,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store, private",
        },
    )


@router.post("/documents/{document_id}/comments", response_model=CommentOut, tags=["editor"])
async def add_comment(
    document_id: str,
    payload: CommentCreateIn,
    x_demo_user_id: Optional[str] = Header(default=None, alias="X-Demo-User-Id"),
    authorization: Optional[str] = Header(default=None, alias="Authorization"),
    db: Session = Depends(get_db),
) -> CommentOut:
    cmt = WorkspaceService(db).add_comment(
        x_demo_user_id, document_id, payload, authorization=authorization
    )
    await presence_hub.broadcast_event(
        cmt.case_id, {"type": "comment_added", "comment_id": cmt.id}
    )
    return cmt


@router.patch("/comments/{comment_id}", response_model=CommentOut, tags=["editor"])
def update_comment_status(
    comment_id: str,
    payload: CommentUpdateIn,
    x_demo_user_id: Optional[str] = Header(default=None, alias="X-Demo-User-Id"),
    authorization: Optional[str] = Header(default=None, alias="Authorization"),
    db: Session = Depends(get_db),
) -> CommentOut:
    return WorkspaceService(db).update_comment_status(
        x_demo_user_id, comment_id, payload, authorization=authorization
    )
