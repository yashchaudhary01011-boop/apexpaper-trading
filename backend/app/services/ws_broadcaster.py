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
        self._lock = asyncio.Lock()

    async def connect(self, ws: WebSocket, user_id: Optional[str] = None) -> None:
        await ws.accept()
        async with self._lock:
            self._connections[ws] = user_id

    async def disconnect(self, ws: WebSocket) -> None:
        async with self._lock:
            self._connections.pop(ws, None)

    async def broadcast(
        self, event_type: str, payload: Dict[str, Any], user_id: Optional[str] = None
    ) -> None:
        if not self._connections:
            return
        message = json.dumps({"type": event_type, "data": payload})
        async with self._lock:
            targets = [
                ws
                for ws, uid in self._connections.items()
                if user_id is None or uid == user_id
            ]

        dead: list[WebSocket] = []
        for ws in targets:
            try:
                await ws.send_text(message)
            except Exception:
                dead.append(ws)

        if dead:
            async with self._lock:
                for ws in dead:
                    self._connections.pop(ws, None)


ws_broadcaster = WebSocketBroadcaster()
