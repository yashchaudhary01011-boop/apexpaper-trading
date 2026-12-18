import asyncio
import json
import logging
from typing import Any, Dict, Optional
from fastapi import WebSocket

logger = logging.getLogger(__name__)


class WebSocketBroadcaster:
    """Manages connected frontend WebSocket clients and broadcasts market & user-scoped account events."""

    def __init__(self) -> None:
        self._connections: Dict[WebSocket, Optional[str]] = {}
        self._admins: set[WebSocket] = set()
        self._lock = asyncio.Lock()

    async def connect(self, ws: WebSocket, user_id: Optional[str] = None, is_admin: bool = False) -> None:
        await ws.accept()
        async with self._lock:
            self._connections[ws] = user_id
            if is_admin:
                self._admins.add(ws)

    async def update_auth(self, ws: WebSocket, user_id: Optional[str], is_admin: bool = False) -> None:
        async with self._lock:
            if ws in self._connections:
                self._connections[ws] = user_id
                if is_admin:
                    self._admins.add(ws)
                else:
                    self._admins.discard(ws)

    async def disconnect(self, ws: WebSocket) -> None:
        async with self._lock:
            self._connections.pop(ws, None)
            self._admins.discard(ws)

    async def disconnect_user(self, user_id: str) -> None:
        async with self._lock:
            targets = [ws for ws, uid in self._connections.items() if uid == user_id]
            for ws in targets:
                self._connections.pop(ws, None)
                self._admins.discard(ws)
        for ws in targets:
            try:
                await ws.close(code=4001, reason="Session revoked")
            except Exception:
                pass

    def stats(self) -> Dict[str, int]:
        total = len(self._connections)
        auth = sum(1 for uid in self._connections.values() if uid is not None)
        return {
            "total_connections": total,
            "authenticated_users": auth,
            "admin_connections": len(self._admins),
            "anonymous_connections": total - auth,
        }

    async def broadcast(
        self,
        event_type: str,
        payload: Dict[str, Any],
        user_id: Optional[str] = None,
        admin_only: bool = False,
    ) -> None:
        if not self._connections:
            return
        message = json.dumps({"type": event_type, "data": payload})
        async with self._lock:
            targets = [
                ws
                for ws, uid in self._connections.items()
                if (not admin_only or ws in self._admins) and (user_id is None or uid == user_id)
            ]

        if not targets:
            return

        async def _send_one(ws: WebSocket) -> Optional[WebSocket]:
            try:
                await asyncio.wait_for(ws.send_text(message), timeout=2.0)
                return None
            except Exception:
                return ws

        results = await asyncio.gather(*(_send_one(ws) for ws in targets))
        dead = [ws for ws in results if ws is not None]

        if dead:
            async with self._lock:
                for ws in dead:
                    self._connections.pop(ws, None)
                    self._admins.discard(ws)


ws_broadcaster = WebSocketBroadcaster()
