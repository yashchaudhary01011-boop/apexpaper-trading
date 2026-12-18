import json
from datetime import datetime, timedelta, timezone
from typing import Literal, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_admin
from app.apexpilot.bot_runner import bot_runner
from app.core.config import get_settings
from app.core.database import get_db
from app.core.monitoring import record_admin_audit, sanitize_text
from app.core.rate_limit import rate_limit_auth
from app.market_data.manager import market_data_manager
from app.models.account import TradingAccount
from app.models.apexpilot import BacktestRun, Strategy, TradingBot
from app.models.beta import AdminAuditLog, BetaFeedback, ProductEvent, ReliabilityEvent, UserSession
from app.models.order import Order
from app.models.position import Position
from app.models.trade import Trade
from app.models.user import User
from app.services.ws_broadcaster import ws_broadcaster

router = APIRouter(
    prefix="/api/founder",
    tags=["founder"],
    dependencies=[Depends(require_admin), Depends(rate_limit_auth)],
)

SESSION_ONLINE_WINDOW_SEC = 120


class UserStatusActionReq(BaseModel):
    action: Literal["approve", "reject", "suspend", "reactivate"]
    reason: str = Field(default="", max_length=250)


class PruneRetentionReq(BaseModel):
    retention_days: int = Field(default=90, ge=7, le=365)


def _as_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt


@router.get("/overview")
async def founder_overview(
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    now = datetime.now(timezone.utc)
    online_cutoff = now - timedelta(seconds=SESSION_ONLINE_WINDOW_SEC)
    day_ago = now - timedelta(days=1)
    week_ago = now - timedelta(days=7)
    month_ago = now - timedelta(days=30)

    total_users = (await db.execute(select(func.count(User.id)))).scalar_one() or 0
    new_24h = (await db.execute(select(func.count(User.id)).where(User.created_at >= day_ago))).scalar_one() or 0
    new_7d = (await db.execute(select(func.count(User.id)).where(User.created_at >= week_ago))).scalar_one() or 0

    sessions = list((await db.execute(select(UserSession).where(UserSession.last_heartbeat_at >= online_cutoff, UserSession.is_active == True))).scalars().all())
    online_users = len({s.user_id for s in sessions})

    events = list((await db.execute(select(ProductEvent).where(ProductEvent.created_at >= month_ago))).scalars().all())
    dau = len({e.user_id for e in events if _as_utc(e.created_at) >= day_ago})
    wau = len({e.user_id for e in events if _as_utc(e.created_at) >= week_ago})
    mau = len({e.user_id for e in events})

    total_trades = (await db.execute(select(func.count(Trade.id)))).scalar_one() or 0
    active_bots = (await db.execute(select(func.count(TradingBot.id)).where(TradingBot.status == "ACTIVE"))).scalar_one() or 0
    total_backtests = (await db.execute(select(func.count(BacktestRun.id)))).scalar_one() or 0
    platform_errors = (
        await db.execute(
            select(func.count(ReliabilityEvent.id)).where(
                ReliabilityEvent.event_type.in_(["api_failure", "bot_error", "backtest_failure"])
            )
        )
    ).scalar_one() or 0

    return {
        "total_registered_users": total_users,
        "online_users": online_users,
        "dau": dau,
        "wau": wau,
        "mau": mau,
        "new_registrations_24h": new_24h,
        "new_registrations_7d": new_7d,
        "total_paper_trades": total_trades,
        "active_bots": active_bots,
        "total_backtests": total_backtests,
        "platform_errors": platform_errors,
    }


@router.get("/users/live")
async def founder_live_users(
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    now = datetime.now(timezone.utc)
    online_cutoff = now - timedelta(seconds=SESSION_ONLINE_WINDOW_SEC)

    users = list((await db.execute(select(User).order_by(User.created_at.desc()))).scalars().all())
    sessions = list((await db.execute(select(UserSession).order_by(UserSession.last_heartbeat_at.desc()))).scalars().all())
    latest_session = {}
    for s in sessions:
        if s.user_id not in latest_session:
            latest_session[s.user_id] = s

    rows = []
    for u in users:
        sess = latest_session.get(u.id)
        hb = _as_utc(sess.last_heartbeat_at) if sess else None
        is_online = bool(sess and sess.is_active and hb and hb >= online_cutoff)
        rows.append(
            {
                "user_id": u.id,
                "username": u.username,
                "email": u.email,
                "role": u.role,
                "beta_status": u.beta_status,
                "is_active": u.is_active,
                "created_at": u.created_at,
                "online": is_online,
                "last_activity": hb,
                "current_session": sess.session_key if sess else None,
                "current_page": sess.current_page if sess else None,
                "last_action": sess.last_action if sess else None,
                "device": sess.device if sess else None,
            }
        )
    return rows


@router.get("/timeline")
async def founder_activity_timeline(
    user_id: Optional[str] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    q = select(ProductEvent).order_by(ProductEvent.created_at.desc()).limit(limit)
    if user_id:
        q = q.where(ProductEvent.user_id == user_id)
    evs = list((await db.execute(q)).scalars().all())

    users = {u.id: u.username for u in (await db.execute(select(User))).scalars().all()}
    return [
        {
            "id": e.id,
            "user_id": e.user_id,
            "username": users.get(e.user_id, "unknown"),
            "event_name": e.event_name,
            "object_id": e.object_id,
            "properties": json.loads(e.properties_json or "{}"),
            "created_at": e.created_at,
        }
        for e in evs
    ]


@router.get("/users/{user_id}")
async def founder_user_details(
    user_id: str,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    u = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if not u:
        raise HTTPException(status_code=404, detail="User not found")

    accounts = list((await db.execute(select(TradingAccount).where(TradingAccount.user_id == user_id))).scalars().all())
    acc_ids = [a.id for a in accounts]

    orders = list((await db.execute(select(Order).where(Order.account_id.in_(acc_ids)).order_by(Order.created_at.desc()).limit(50))).scalars().all()) if acc_ids else []
    trades = list((await db.execute(select(Trade).where(Trade.account_id.in_(acc_ids)).order_by(Trade.closed_at.desc()).limit(50))).scalars().all()) if acc_ids else []
    positions = list((await db.execute(select(Position).where(Position.account_id.in_(acc_ids)))).scalars().all()) if acc_ids else []
    strategies = list((await db.execute(select(Strategy).where(Strategy.user_id == user_id))).scalars().all())
    bots = list((await db.execute(select(TradingBot).where(TradingBot.user_id == user_id))).scalars().all())
    backtests = list((await db.execute(select(BacktestRun).where(BacktestRun.user_id == user_id).order_by(BacktestRun.created_at.desc()).limit(25))).scalars().all())
    events = list((await db.execute(select(ProductEvent).where(ProductEvent.user_id == user_id).order_by(ProductEvent.created_at.desc()).limit(100))).scalars().all())
    feedbacks = list((await db.execute(select(BetaFeedback).where(BetaFeedback.user_id == user_id).order_by(BetaFeedback.created_at.desc()))).scalars().all())

    await record_admin_audit(db, admin.id, admin.username, "view_user_detail", "user", user_id, f"Inspected {u.username}")
    await db.commit()

    return {
        "data_classification": "PAPER_TRADING_SIMULATED_ONLY",
        "profile": {
            "id": u.id,
            "username": u.username,
            "email": u.email,
            "role": u.role,
            "beta_status": u.beta_status,
            "is_active": u.is_active,
            "created_at": u.created_at,
        },
        "accounts": [
            {
                "id": a.id,
                "name": a.name,
                "balance_virtual_usd": round(a.balance, 2),
                "realized_pnl_virtual_usd": round(a.realized_pnl, 2),
                "total_fees_paid": round(a.total_fees_paid, 2),
            }
            for a in accounts
        ],
        "open_positions": [
            {"id": p.id, "symbol": p.symbol, "side": p.side, "quantity": p.quantity, "avg_entry_price": p.avg_entry_price, "leverage": p.leverage}
            for p in positions
        ],
        "orders": [
            {"id": o.id, "symbol": o.symbol, "side": o.side, "order_type": o.order_type, "quantity": o.quantity, "status": o.status, "created_at": o.created_at}
            for o in orders
        ],
        "trades": [
            {"id": t.id, "symbol": t.symbol, "side": t.side, "quantity": t.quantity, "net_pnl": round(t.net_pnl, 2), "close_reason": t.close_reason, "closed_at": t.closed_at}
            for t in trades
        ],
        "strategies": [{"id": s.id, "name": s.name, "version": s.version, "dna_hash": s.dna_hash} for s in strategies],
        "bots": [{"id": b.id, "name": b.name, "status": b.status, "timeframe": b.timeframe} for b in bots],
        "backtests": [
            {"id": bt.id, "strategy_id": bt.strategy_id, "timeframe": bt.timeframe, "created_at": bt.created_at}
            for bt in backtests
        ],
        "feature_usage": [{"event_name": e.event_name, "object_id": e.object_id, "created_at": e.created_at} for e in events],
        "feedback": [
            {"id": f.id, "category": f.category, "rating": f.rating, "message": f.message, "created_at": f.created_at}
            for f in feedbacks
        ],
    }


@router.post("/users/{user_id}/status")
async def founder_update_user_status(
    user_id: str,
    payload: UserStatusActionReq,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    u = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if not u:
        raise HTTPException(status_code=404, detail="User not found")
    if u.id == admin.id and payload.action in ("suspend", "reject"):
        raise HTTPException(status_code=400, detail="Cannot suspend or reject your own admin account")

    if payload.action == "approve":
        u.beta_status = "APPROVED"
        u.is_active = True
    elif payload.action == "reject":
        u.beta_status = "REJECTED"
        u.is_active = False
        u.token_version = (getattr(u, "token_version", 1) or 1) + 1
    elif payload.action == "suspend":
        u.beta_status = "SUSPENDED"
        u.is_active = False
        u.token_version = (getattr(u, "token_version", 1) or 1) + 1
    elif payload.action == "reactivate":
        u.beta_status = "APPROVED"
        u.is_active = True

    await record_admin_audit(
        db,
        admin.id,
        admin.username,
        f"user_{payload.action}",
        "user",
        u.id,
        sanitize_text(payload.reason or f"Set {u.username} to {u.beta_status}", 250),
    )
    await db.commit()
    if payload.action in ("reject", "suspend"):
        from app.services.ws_broadcaster import ws_broadcaster

        await ws_broadcaster.disconnect_user(u.id)
    return {"user_id": u.id, "beta_status": u.beta_status, "is_active": u.is_active}


@router.get("/system-health")
async def founder_system_health(
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    settings = get_settings()
    db_ok = False
    try:
        await db.execute(text("SELECT 1"))
        db_ok = True
    except Exception:
        db_ok = False

    mh = market_data_manager.health()
    now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
    rel = list((await db.execute(select(ReliabilityEvent).order_by(ReliabilityEvent.created_at.desc()).limit(500))).scalars().all())
    api_failures = sum(1 for r in rel if r.event_type == "api_failure")
    bot_errors = sum(1 for r in rel if r.event_type == "bot_error")

    return {
        "backend_status": "healthy",
        "environment": settings.ENVIRONMENT,
        "frontend_origins": settings.cors_origins_list,
        "database_connected": db_ok,
        "database_dialect": "postgresql" if "postgres" in settings.DATABASE_URL else "sqlite",
        "websocket": ws_broadcaster.stats(),
        "market_data": {
            "provider": mh.provider_name,
            "connected": mh.connected,
            "is_live": mh.is_live_market_data,
            "age_ms": (now_ms - mh.last_tick_ms) if mh.last_tick_ms else None,
        },
        "failed_api_requests": api_failures,
        "bot_execution_errors": bot_errors,
        "background_workers": {
            "market_data_running": market_data_manager._running,
            "bot_runner_running": bot_runner._running,
        },
    }


@router.get("/audit-logs")
async def founder_audit_logs(
    limit: int = Query(default=100, ge=1, le=500),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    logs = list((await db.execute(select(AdminAuditLog).order_by(AdminAuditLog.created_at.desc()).limit(limit))).scalars().all())
    return [
        {
            "id": l.id,
            "admin_username": l.admin_username,
            "action": l.action,
            "target_type": l.target_type,
            "target_id": l.target_id,
            "detail": l.detail,
            "created_at": l.created_at,
        }
        for l in logs
    ]


@router.post("/retention/prune")
async def founder_prune_retention(
    payload: PruneRetentionReq,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    cutoff = datetime.now(timezone.utc) - timedelta(days=payload.retention_days)
    r1 = await db.execute(delete(ProductEvent).where(ProductEvent.created_at < cutoff))
    r2 = await db.execute(delete(ReliabilityEvent).where(ReliabilityEvent.created_at < cutoff))
    r3 = await db.execute(delete(UserSession).where(UserSession.last_heartbeat_at < cutoff))
    await record_admin_audit(
        db,
        admin.id,
        admin.username,
        "retention_prune",
        "system",
        str(payload.retention_days),
        f"Pruned records older than {payload.retention_days} days",
    )
    await db.commit()
    return {
        "pruned_product_events": r1.rowcount or 0,
        "pruned_reliability_events": r2.rowcount or 0,
        "pruned_sessions": r3.rowcount or 0,
    }
