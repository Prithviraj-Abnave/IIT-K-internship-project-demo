from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query, WebSocket, WebSocketDisconnect
from sqlalchemy.orm import Session

from app.db.session import get_db, get_session_factory
from app.schemas.workspace import PresenceMemberOut, RecoveryResolveIn, RevisionOut
from app.services.presence import presence_hub
from app.services.workspace_service import WorkspaceService

router = APIRouter()


@router.get("/cases/{case_id}/presence", response_model=list[PresenceMemberOut], tags=["activity"])
def get_case_presence(
    case_id: str,
    x_demo_user_id: Optional[str] = Header(default=None, alias="X-Demo-User-Id"),
    authorization: Optional[str] = Header(default=None, alias="Authorization"),
    db: Session = Depends(get_db),
) -> list[PresenceMemberOut]:
    return WorkspaceService(db).get_case_presence(
        x_demo_user_id, case_id, authorization=authorization
    )


@router.post("/cases/{case_id}/recovery/resolve", response_model=RevisionOut, tags=["activity"])
async def resolve_offline_recovery(
    case_id: str,
    payload: RecoveryResolveIn,
    x_demo_user_id: Optional[str] = Header(default=None, alias="X-Demo-User-Id"),
    authorization: Optional[str] = Header(default=None, alias="Authorization"),
    db: Session = Depends(get_db),
) -> RevisionOut:
    rev = WorkspaceService(db).resolve_offline_recovery(
        x_demo_user_id, case_id, payload, authorization=authorization
    )
    await presence_hub.broadcast_event(
        case_id, {"type": "recovery_resolved", "revision_id": rev.id, "branch_id": rev.branch_id}
    )
    return rev


@router.websocket("/ws/cases/{case_id}")
async def case_collaboration_ws(
    websocket: WebSocket,
    case_id: str,
    user_id: Optional[str] = Query(default=None),
    token: Optional[str] = Query(default=None),
    document_id: Optional[str] = Query(default=None),
    branch_id: Optional[str] = Query(default=None),
) -> None:
    auth_header = f"Bearer {token}" if token else None
    factory = get_session_factory()
    with factory() as db:
        try:
            user, _, membership = WorkspaceService(db)._require_case_access(
                user_id, case_id, authorization=auth_header
            )
        except HTTPException:
            await websocket.close(code=1008)
            return

    await presence_hub.connect(
        case_id=case_id,
        user_id=user.id,
        full_name=user.full_name,
        role=membership.role,
        websocket=websocket,
        active_document_id=document_id,
        active_branch_id=branch_id,
    )
    try:
        while True:
            msg = await websocket.receive_json()
            if not isinstance(msg, dict):
                continue
            # Re-verify membership on every incoming frame
            with factory() as db:
                try:
                    WorkspaceService(db)._require_case_access(
                        user.id, case_id, authorization=auth_header
                    )
                except HTTPException:
                    await websocket.send_json({"type": "access_revoked", "case_id": case_id})
                    await websocket.close(code=1008)
                    break

            msg_type = msg.get("type")
            if msg_type == "heartbeat":
                await presence_hub.update_state(
                    case_id=case_id,
                    user_id=user.id,
                    status=str(msg.get("status") or "online"),
                    active_document_id=msg.get("active_document_id"),
                    active_branch_id=msg.get("active_branch_id"),
                )
            elif msg_type == "clause_edit":
                if membership.role not in {"partner", "editor"}:
                    continue
                await presence_hub.broadcast_event(
                    case_id,
                    {
                        "type": "clause_edit",
                        "user_id": user.id,
                        "full_name": user.full_name,
                        "document_id": msg.get("document_id"),
                        "branch_id": msg.get("branch_id"),
                        "clause_id": msg.get("clause_id"),
                        "heading": msg.get("heading"),
                        "text": msg.get("text"),
                        "sent_at_ms": msg.get("sent_at_ms"),
                    },
                    exclude_user_id=user.id,
                )
    except WebSocketDisconnect:
        await presence_hub.disconnect(case_id, user.id)
    except Exception:
        await presence_hub.disconnect(case_id, user.id)
