from datetime import datetime, timezone
from typing import Any
from fastapi import WebSocket


class CasePresenceHub:
    """In-memory WebSocket connection & presence hub keyed by case_id."""

    def __init__(self) -> None:
        # case_id -> user_id -> (WebSocket, info_dict)
        self._connections: dict[str, dict[str, tuple[WebSocket, dict[str, Any]]]] = {}

    async def connect(
        self,
        case_id: str,
        user_id: str,
        full_name: str,
        role: str,
        websocket: WebSocket,
        active_document_id: str | None = None,
        active_branch_id: str | None = None,
    ) -> None:
        await websocket.accept()
        case_map = self._connections.setdefault(case_id, {})
        case_map[user_id] = (
            websocket,
            {
                "user_id": user_id,
                "full_name": full_name,
                "role": role,
                "status": "online",
                "last_seen": datetime.now(timezone.utc).isoformat(),
                "active_document_id": active_document_id,
                "active_branch_id": active_branch_id,
            },
        )
        await self.broadcast_presence(case_id)

    async def disconnect(self, case_id: str, user_id: str) -> None:
        case_map = self._connections.get(case_id)
        if case_map and user_id in case_map:
            del case_map[user_id]
            if not case_map:
                del self._connections[case_id]
        await self.broadcast_presence(case_id)

    async def revoke_user(self, case_id: str, user_id: str, reason: str = "Case access removed") -> None:
        """Immediately notify and close any active WebSocket session for a revoked user."""
        case_map = self._connections.get(case_id)
        if case_map and user_id in case_map:
            ws, _ = case_map.pop(user_id)
            if not case_map:
                del self._connections[case_id]
            try:
                await ws.send_json({"type": "access_revoked", "case_id": case_id, "reason": reason})
                await ws.close(code=1008)
            except Exception:
                pass
            await self.broadcast_presence(case_id)

    def get_online_members(self, case_id: str) -> list[dict[str, Any]]:
        case_map = self._connections.get(case_id, {})
        return [info for _, info in case_map.values()]

    async def update_state(
        self,
        case_id: str,
        user_id: str,
        status: str = "online",
        active_document_id: str | None = None,
        active_branch_id: str | None = None,
    ) -> None:
        case_map = self._connections.get(case_id)
        if case_map and user_id in case_map:
            ws, info = case_map[user_id]
            info["status"] = status
            info["last_seen"] = datetime.now(timezone.utc).isoformat()
            if active_document_id is not None:
                info["active_document_id"] = active_document_id
            if active_branch_id is not None:
                info["active_branch_id"] = active_branch_id
            case_map[user_id] = (ws, info)
            await self.broadcast_presence(case_id)

    async def broadcast_event(
        self, case_id: str, payload: dict[str, Any], exclude_user_id: str | None = None
    ) -> None:
        case_map = list(self._connections.get(case_id, {}).items())
        dead: list[str] = []
        for uid, (ws, _) in case_map:
            if exclude_user_id and uid == exclude_user_id:
                continue
            try:
                await ws.send_json(payload)
            except Exception:
                dead.append(uid)
        for uid in dead:
            await self.disconnect(case_id, uid)

    async def broadcast_presence(self, case_id: str) -> None:
        await self.broadcast_event(
            case_id,
            {"type": "presence", "members": self.get_online_members(case_id)},
        )


presence_hub = CasePresenceHub()
