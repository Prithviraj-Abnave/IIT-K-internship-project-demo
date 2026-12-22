from typing import Optional

from fastapi import APIRouter, Depends, File, Form, Header, Query, UploadFile
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.workspace import (
    CaseDetailOut,
    DocumentOut,
    DocumentPreviewOut,
    DocumentUpdateIn,
    FolderCreateIn,
    FolderOut,
    FolderUpdateIn,
    SearchResultsOut,
)
from app.services.presence import presence_hub
from app.services.workspace_service import WorkspaceService

router = APIRouter()


@router.get("/cases/{case_id}", response_model=CaseDetailOut, tags=["cases"])
def get_case_detail(
    case_id: str,
    x_demo_user_id: Optional[str] = Header(default=None, alias="X-Demo-User-Id"),
    authorization: Optional[str] = Header(default=None, alias="Authorization"),
    db: Session = Depends(get_db),
) -> CaseDetailOut:
    return WorkspaceService(db).get_case_detail(
        x_demo_user_id, case_id, authorization=authorization
    )


@router.get("/search", response_model=SearchResultsOut, tags=["documents"])
def search_workspace(
    q: str = Query(..., min_length=1),
    case_id: Optional[str] = Query(default=None),
    x_demo_user_id: Optional[str] = Header(default=None, alias="X-Demo-User-Id"),
    authorization: Optional[str] = Header(default=None, alias="Authorization"),
    db: Session = Depends(get_db),
) -> SearchResultsOut:
    return WorkspaceService(db).search_workspace(
        x_demo_user_id, q, case_id=case_id, authorization=authorization
    )


@router.post("/cases/{case_id}/folders", response_model=FolderOut, tags=["documents"])
def create_folder(
    case_id: str,
    payload: FolderCreateIn,
    x_demo_user_id: Optional[str] = Header(default=None, alias="X-Demo-User-Id"),
    authorization: Optional[str] = Header(default=None, alias="Authorization"),
    db: Session = Depends(get_db),
) -> FolderOut:
    return WorkspaceService(db).create_folder(
        x_demo_user_id, case_id, payload, authorization=authorization
    )


@router.patch("/folders/{folder_id}", response_model=FolderOut, tags=["documents"])
def update_folder(
    folder_id: str,
    payload: FolderUpdateIn,
    x_demo_user_id: Optional[str] = Header(default=None, alias="X-Demo-User-Id"),
    authorization: Optional[str] = Header(default=None, alias="Authorization"),
    db: Session = Depends(get_db),
) -> FolderOut:
    return WorkspaceService(db).update_folder(
        x_demo_user_id, folder_id, payload, authorization=authorization
    )


@router.post("/cases/{case_id}/documents", response_model=DocumentOut, tags=["documents"])
async def upload_document(
    case_id: str,
    file: UploadFile = File(...),
    title: Optional[str] = Form(default=None),
    folder_id: Optional[str] = Form(default=None),
    x_demo_user_id: Optional[str] = Header(default=None, alias="X-Demo-User-Id"),
    authorization: Optional[str] = Header(default=None, alias="Authorization"),
    db: Session = Depends(get_db),
) -> DocumentOut:
    doc = await WorkspaceService(db).upload_document(
        x_demo_user_id, case_id, file, title=title, folder_id=folder_id, authorization=authorization
    )
    await presence_hub.broadcast_event(
        case_id, {"type": "document_uploaded", "document_id": doc.id, "title": doc.title}
    )
    return doc


@router.get("/documents/{document_id}", response_model=DocumentOut, tags=["documents"])
def get_document(
    document_id: str,
    x_demo_user_id: Optional[str] = Header(default=None, alias="X-Demo-User-Id"),
    authorization: Optional[str] = Header(default=None, alias="Authorization"),
    db: Session = Depends(get_db),
) -> DocumentOut:
    return WorkspaceService(db).get_document(
        x_demo_user_id, document_id, authorization=authorization
    )


@router.get("/documents/{document_id}/preview", response_model=DocumentPreviewOut, tags=["documents"])
def preview_document(
    document_id: str,
    version_number: Optional[int] = Query(default=None),
    x_demo_user_id: Optional[str] = Header(default=None, alias="X-Demo-User-Id"),
    authorization: Optional[str] = Header(default=None, alias="Authorization"),
    db: Session = Depends(get_db),
) -> DocumentPreviewOut:
    return WorkspaceService(db).preview_document(
        x_demo_user_id, document_id, version_number=version_number, authorization=authorization
    )


@router.get("/documents/{document_id}/download", tags=["documents"])
def download_document(
    document_id: str,
    version_number: Optional[int] = Query(default=None),
    x_demo_user_id: Optional[str] = Header(default=None, alias="X-Demo-User-Id"),
    authorization: Optional[str] = Header(default=None, alias="Authorization"),
    db: Session = Depends(get_db),
) -> Response:
    content, filename, mime_type = WorkspaceService(db).get_document_bytes(
        x_demo_user_id, document_id, version_number=version_number, authorization=authorization
    )
    return Response(
        content=content,
        media_type=mime_type,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store, private",
        },
    )


@router.get("/documents/{document_id}/file", tags=["documents"])
def view_document_inline(
    document_id: str,
    version_number: Optional[int] = Query(default=None),
    demo_user_id: Optional[str] = Query(default=None),
    x_demo_user_id: Optional[str] = Header(default=None, alias="X-Demo-User-Id"),
    authorization: Optional[str] = Header(default=None, alias="Authorization"),
    db: Session = Depends(get_db),
) -> Response:
    content, filename, mime_type = WorkspaceService(db).get_document_bytes(
        x_demo_user_id or demo_user_id,
        document_id,
        version_number=version_number,
        authorization=authorization,
    )
    return Response(
        content=content,
        media_type=mime_type,
        headers={
            "Content-Disposition": f'inline; filename="{filename}"',
            "Cache-Control": "no-store, private",
        },
    )


@router.patch("/documents/{document_id}", response_model=DocumentOut, tags=["documents"])
def update_document(
    document_id: str,
    payload: DocumentUpdateIn,
    x_demo_user_id: Optional[str] = Header(default=None, alias="X-Demo-User-Id"),
    authorization: Optional[str] = Header(default=None, alias="Authorization"),
    db: Session = Depends(get_db),
) -> DocumentOut:
    return WorkspaceService(db).update_document(
        x_demo_user_id, document_id, payload, authorization=authorization
    )


@router.post("/documents/{document_id}/activate-replacement", response_model=DocumentOut, tags=["documents"])
def activate_replacement_version(
    document_id: str,
    version_number: int = Query(default=2),
    x_demo_user_id: Optional[str] = Header(default=None, alias="X-Demo-User-Id"),
    authorization: Optional[str] = Header(default=None, alias="Authorization"),
    db: Session = Depends(get_db),
) -> DocumentOut:
    return WorkspaceService(db).activate_replacement_version(
        x_demo_user_id, document_id, version_number=version_number, authorization=authorization
    )
