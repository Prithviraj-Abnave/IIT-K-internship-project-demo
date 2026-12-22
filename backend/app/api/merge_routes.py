from typing import Optional

from fastapi import APIRouter, Depends, Header, Query
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.workspace import (
    BranchCreateIn,
    BranchDiffOut,
    BranchOut,
    CaseRevisionsStateOut,
    MergeBranchIn,
    MergeResultOut,
    RestoreRevisionIn,
    ReviewDecisionIn,
    ReviewRequestCreateIn,
    ReviewRequestDetailOut,
    RevisionOut,
)
from app.services.workspace_service import WorkspaceService

router = APIRouter()


@router.get("/cases/{case_id}/revisions", response_model=CaseRevisionsStateOut, tags=["revisions"])
def get_case_revisions(
    case_id: str,
    x_demo_user_id: Optional[str] = Header(default=None, alias="X-Demo-User-Id"),
    authorization: Optional[str] = Header(default=None, alias="Authorization"),
    db: Session = Depends(get_db),
) -> CaseRevisionsStateOut:
    return WorkspaceService(db).get_case_revisions_state(
        x_demo_user_id, case_id, authorization=authorization
    )


@router.post("/cases/{case_id}/branches", response_model=BranchOut, tags=["revisions"])
def create_branch(
    case_id: str,
    payload: BranchCreateIn,
    x_demo_user_id: Optional[str] = Header(default=None, alias="X-Demo-User-Id"),
    authorization: Optional[str] = Header(default=None, alias="Authorization"),
    db: Session = Depends(get_db),
) -> BranchOut:
    return WorkspaceService(db).create_branch(
        x_demo_user_id, case_id, payload, authorization=authorization
    )


@router.post("/revisions/{revision_id}/restore", response_model=RevisionOut, tags=["revisions"])
def restore_revision(
    revision_id: str,
    payload: RestoreRevisionIn,
    x_demo_user_id: Optional[str] = Header(default=None, alias="X-Demo-User-Id"),
    authorization: Optional[str] = Header(default=None, alias="Authorization"),
    db: Session = Depends(get_db),
) -> RevisionOut:
    return WorkspaceService(db).restore_revision(
        x_demo_user_id, revision_id, payload, authorization=authorization
    )


@router.post("/cases/{case_id}/review-requests", response_model=ReviewRequestDetailOut, tags=["reviews"])
def create_review_request(
    case_id: str,
    payload: ReviewRequestCreateIn,
    x_demo_user_id: Optional[str] = Header(default=None, alias="X-Demo-User-Id"),
    authorization: Optional[str] = Header(default=None, alias="Authorization"),
    db: Session = Depends(get_db),
) -> ReviewRequestDetailOut:
    return WorkspaceService(db).create_review_request(
        x_demo_user_id, case_id, payload, authorization=authorization
    )


@router.post("/reviews/{review_id}/decision", response_model=ReviewRequestDetailOut, tags=["reviews"])
def submit_review_decision(
    review_id: str,
    payload: ReviewDecisionIn,
    x_demo_user_id: Optional[str] = Header(default=None, alias="X-Demo-User-Id"),
    authorization: Optional[str] = Header(default=None, alias="Authorization"),
    db: Session = Depends(get_db),
) -> ReviewRequestDetailOut:
    return WorkspaceService(db).submit_review_decision(
        x_demo_user_id, review_id, payload, authorization=authorization
    )


@router.get("/branches/{branch_id}/diff", response_model=BranchDiffOut, tags=["revisions"])
def get_branch_diff(
    branch_id: str,
    target_branch_id: Optional[str] = Query(default=None),
    x_demo_user_id: Optional[str] = Header(default=None, alias="X-Demo-User-Id"),
    authorization: Optional[str] = Header(default=None, alias="Authorization"),
    db: Session = Depends(get_db),
) -> BranchDiffOut:
    return WorkspaceService(db).get_branch_diff(
        x_demo_user_id, branch_id, target_branch_id=target_branch_id, authorization=authorization
    )


@router.post("/branches/{branch_id}/merge", response_model=MergeResultOut, tags=["revisions"])
async def merge_branch(
    branch_id: str,
    payload: MergeBranchIn,
    x_demo_user_id: Optional[str] = Header(default=None, alias="X-Demo-User-Id"),
    authorization: Optional[str] = Header(default=None, alias="Authorization"),
    db: Session = Depends(get_db),
) -> MergeResultOut:
    return WorkspaceService(db).merge_branch(
        x_demo_user_id, branch_id, payload, authorization=authorization
    )
