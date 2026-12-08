import json
from dataclasses import asdict
from typing import Optional
from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect

from sqlalchemy import select
from app.core.database import AsyncSessionLocal
from app.core.monitoring import record_reliability_event
from app.core.security import decode_access_token
from app.market_data.manager import market_data_manager
from app.models.user import User
from app.services.ws_broadcaster import ws_broadcaster

router = APIRouter(tags=["websocket"])


@router.websocket("/ws/stream")
async def websocket_stream(ws: WebSocket, token: Optional[str] = Query(default=None)):
    user_id = decode_access_token(token) if token else None
    if token and not user_id:
        await ws.close(code=4001, reason="Invalid or expired token")
        return

    is_admin = False
    if user_id:
        async with AsyncSessionLocal() as db:
            u = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
            if not u or not u.is_active or u.beta_status in ("SUSPENDED", "REJECTED", "PENDING"):
                await ws.close(code=4003, reason="Account inactive or restricted")
                return
            is_admin = bool(u.is_admin or u.role == "ADMIN")

    await ws_broadcaster.connect(ws, user_id=user_id, is_admin=is_admin)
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
            if msg == "ping":
                await ws.send_text(
                    json.dumps(
                        {
                            "type": "pong",
                            "data": {"health": asdict(market_data_manager.health())},
                        }
                    )
                )
    except WebSocketDisconnect:
        await ws_broadcaster.disconnect(ws)
    except Exception as exc:
        await record_reliability_event("ws_disconnect", "warning", "/ws/stream", str(exc))
        await ws_broadcaster.disconnect(ws)
