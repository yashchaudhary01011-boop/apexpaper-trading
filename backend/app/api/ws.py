import json
import time
from dataclasses import asdict
from typing import Optional
from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect

from sqlalchemy import select
from app.api.deps import AUTH_COOKIE_NAME
from app.core.config import get_settings
from app.core.database import AsyncSessionLocal
from app.core.monitoring import record_reliability_event
from app.core.security import decode_access_token_payload
from app.market_data.manager import market_data_manager
from app.models.user import User
from app.services.ws_broadcaster import ws_broadcaster

router = APIRouter(tags=["websocket"])

MAX_WS_MESSAGE_BYTES = 4096
MIN_PING_INTERVAL_SEC = 1.0


async def _authenticate_ws_token(raw_token: str) -> tuple[Optional[str], bool, Optional[str]]:
    payload = decode_access_token_payload(raw_token)
    if not payload:
        return None, False, "Invalid or expired token"
    user_id = payload["sub"]
    async with AsyncSessionLocal() as db:
        u = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
        if not u or not u.is_active or u.beta_status in ("SUSPENDED", "REJECTED", "PENDING"):
            return None, False, "Account inactive or restricted"
        tok_tv = payload.get("tv")
        user_tv = getattr(u, "token_version", 1) or 1
        if tok_tv is not None and int(tok_tv) != int(user_tv):
            return None, False, "Session revoked"
        return u.id, bool(u.is_admin or u.role == "ADMIN"), None


@router.websocket("/ws/stream")
async def websocket_stream(ws: WebSocket, token: Optional[str] = Query(default=None)):
    settings = get_settings()
    origin = ws.headers.get("origin")
    if origin and settings.ENVIRONMENT.lower() not in {"development", "dev", "local", "test"}:
        if origin not in settings.cors_origins_list:
            await ws.close(code=4003, reason="Origin not allowed")
            return

    initial_token = ws.cookies.get(AUTH_COOKIE_NAME) or token
    user_id: Optional[str] = None
    is_admin = False
    if initial_token:
        user_id, is_admin, err = await _authenticate_ws_token(initial_token)
        if err:
            await ws.close(code=4001 if "token" in err.lower() or "revoked" in err.lower() else 4003, reason=err)
            return

    await ws_broadcaster.connect(ws, user_id=user_id, is_admin=is_admin)
    last_ping_at = 0.0
    try:
        # Send initial market snapshot & health immediately upon connect
        await ws.send_text(
            json.dumps(
                {
                    "type": "snapshot",
                    "data": {
                        "health": asdict(market_data_manager.health()),
                        "ticks": {
                            sym: asdict(t) for sym, t in market_data_manager.latest_ticks.items()
                        },
                    },
                }
            )
        )
        while True:
            msg = await ws.receive_text()
            if len(msg.encode("utf-8", errors="ignore")) > MAX_WS_MESSAGE_BYTES:
                await ws.close(code=1009, reason="Message too large")
                await ws_broadcaster.disconnect(ws)
                return
            if msg == "ping":
                now = time.monotonic()
                if now - last_ping_at < MIN_PING_INTERVAL_SEC:
                    continue
                last_ping_at = now
                await ws.send_text(
                    json.dumps(
                        {
                            "type": "pong",
                            "data": {"health": asdict(market_data_manager.health())},
                        }
                    )
                )
            elif msg.startswith("{"):
                try:
                    frame = json.loads(msg)
                except Exception:
                    continue
                if isinstance(frame, dict) and frame.get("type") == "auth" and isinstance(frame.get("token"), str):
                    uid, admin_flag, err = await _authenticate_ws_token(frame["token"])
                    if err:
                        await ws.close(code=4001, reason=err)
                        await ws_broadcaster.disconnect(ws)
                        return
                    await ws_broadcaster.update_auth(ws, user_id=uid, is_admin=admin_flag)
                    await ws.send_text(json.dumps({"type": "auth_ok", "data": {"user_id": uid}}))
    except WebSocketDisconnect:
        await ws_broadcaster.disconnect(ws)
    except Exception as exc:
        await record_reliability_event("ws_disconnect", "warning", "/ws/stream", str(exc))
        await ws_broadcaster.disconnect(ws)
