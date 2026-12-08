import json
import secrets
from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Literal, Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, require_admin
from app.core.database import get_db
from app.core.monitoring import get_or_create_beta_access, record_admin_audit, record_product_event, sanitize_text
from app.market_data.manager import market_data_manager
from app.models.beta import BetaFeedback, BetaInvite, ProductEvent, ReliabilityEvent, UserSession
from app.models.user import User

router = APIRouter(prefix="/api/beta", tags=["beta"])

ALLOWED_EVENTS = {
    "signup_completed",
    "login_completed",
    "demo_account_created",
    "first_market_opened",
    "first_chart_viewed",
    "first_paper_trade_placed",
    "first_trade_closed",
    "first_strategy_created",
    "first_backtest_completed",
    "first_bot_created",
    "first_bot_activated",
    "user_returned_1d",
    "user_returned_7d",
    "user_returned_14d",
    "feature_used",
    "onboarding_completed",
    "onboarding_skipped",
}


class TrackEventReq(BaseModel):
    event_name: str = Field(min_length=2, max_length=64)
    object_id: Optional[str] = Field(default=None, max_length=64)
    properties: Optional[Dict[str, Any]] = None


class HeartbeatReq(BaseModel):
    session_key: str = Field(min_length=6, max_length=64)
    current_page: str = Field(default="terminal", max_length=120)
    last_action: str = Field(default="active", max_length=160)
    device: str = Field(default="", max_length=160)


class FeedbackReq(BaseModel):
    category: Literal["bug", "feature", "feedback", "support"]
    rating: Optional[int] = Field(default=None, ge=1, le=5)
    message: str = Field(min_length=3, max_length=2000)
    page: str = Field(default="", max_length=120)
    device: str = Field(default="", max_length=160)
    error_context: str = Field(default="", max_length=1000)


class BetaAccessUpdateReq(BaseModel):
    invite_only_enabled: Optional[bool] = None
    max_beta_users: Optional[int] = Field(default=None, ge=1, le=10000)


class CreateInviteReq(BaseModel):
    code: Optional[str] = Field(default=None, max_length=32)
    email: Optional[str] = Field(default=None, max_length=255)
    max_uses: int = Field(default=1, ge=1, le=100)


@router.post("/events")
async def track_event(
    payload: TrackEventReq,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if payload.event_name not in ALLOWED_EVENTS:
        raise HTTPException(status_code=400, detail="Unsupported event name")
    dedup = payload.event_name.startswith("first_") or payload.event_name.startswith("user_returned_") or payload.event_name.startswith("onboarding_")
    await record_product_event(
        db,
        user.id,
        payload.event_name,
        payload.properties,
        dedup_once=dedup,
        object_id=payload.object_id,
    )
    await db.commit()
    return {"status": "ok", "event_name": payload.event_name}


@router.post("/session/heartbeat")
async def session_heartbeat(
    payload: HeartbeatReq,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    now = datetime.now(timezone.utc)
    res = await db.execute(
        select(UserSession).where(
            UserSession.session_key == payload.session_key,
            UserSession.user_id == user.id,
        )
    )
    sess = res.scalar_one_or_none()
    if not sess:
        sess = UserSession(
            user_id=user.id,
            session_key=payload.session_key,
            current_page=sanitize_text(payload.current_page, 120),
            last_action=sanitize_text(payload.last_action, 160),
            device=sanitize_text(payload.device, 160),
            is_active=True,
            started_at=now,
            last_heartbeat_at=now,
        )
        db.add(sess)
    else:
        sess.current_page = sanitize_text(payload.current_page, 120)
        sess.last_action = sanitize_text(payload.last_action, 160)
        sess.device = sanitize_text(payload.device, 160)
        sess.is_active = True
        sess.last_heartbeat_at = now
    await db.commit()
    return {"status": "ok", "last_heartbeat_at": now}


@router.post("/feedback")
async def submit_feedback(
    payload: FeedbackReq,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    fb = BetaFeedback(
        user_id=user.id,
        category=payload.category,
        rating=payload.rating,
        message=sanitize_text(payload.message, 2000),
        page=sanitize_text(payload.page, 120),
        device=sanitize_text(payload.device, 160),
        error_context=sanitize_text(payload.error_context, 1000),
    )
    db.add(fb)
    await db.commit()
    await db.refresh(fb)
    return {"id": fb.id, "status": "received", "created_at": fb.created_at}


@router.get("/access/status")
async def beta_access_status(db: AsyncSession = Depends(get_db)):
    cfg = await get_or_create_beta_access(db)
    total_users = (await db.execute(select(func.count(User.id)))).scalar_one() or 0
    return {
        "invite_only_enabled": cfg.invite_only_enabled,
        "max_beta_users": cfg.max_beta_users,
        "spots_remaining": max(0, cfg.max_beta_users - total_users),
    }


@router.get("/admin/dashboard")
async def admin_beta_dashboard(
    user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    now = datetime.now(timezone.utc)
    day_ago = now - timedelta(days=1)
    week_ago = now - timedelta(days=7)

    users = list((await db.execute(select(User))).scalars().all())
    total_users = len(users)
    active_users = sum(1 for u in users if u.is_active)

    events = list((await db.execute(select(ProductEvent).order_by(ProductEvent.created_at.desc()).limit(5000))).scalars().all())
    dau_users = {
        e.user_id
        for e in events
        if (e.created_at.replace(tzinfo=timezone.utc) if e.created_at.tzinfo is None else e.created_at) >= day_ago
    }
    wau_users = {
        e.user_id
        for e in events
        if (e.created_at.replace(tzinfo=timezone.utc) if e.created_at.tzinfo is None else e.created_at) >= week_ago
    }

    funnel_users: Dict[str, set] = {}
    feature_counts: Counter = Counter()
    for e in events:
        funnel_users.setdefault(e.event_name, set()).add(e.user_id)
        if e.event_name == "feature_used":
            try:
                feat = json.loads(e.properties_json or "{}").get("feature")
                if feat:
                    feature_counts[feat] += 1
            except Exception:
                pass
        elif e.event_name.startswith("first_"):
            feature_counts[e.event_name] += 1

    trade_users = len(funnel_users.get("first_paper_trade_placed", set()))
    bot_users = len(funnel_users.get("first_bot_created", set()))
    first_trade_conv = round((trade_users / total_users * 100.0), 1) if total_users > 0 else 0.0
    bot_conv = round((bot_users / total_users * 100.0), 1) if total_users > 0 else 0.0

    rel_events = list(
        (await db.execute(select(ReliabilityEvent).order_by(ReliabilityEvent.created_at.desc()).limit(1000))).scalars().all()
    )
    latencies = [r.latency_ms for r in rel_events if r.latency_ms is not None]
    avg_resp_ms = round(sum(latencies) / len(latencies), 1) if latencies else 0.0

    rel_counts = Counter(r.event_type for r in rel_events)
    critical_errors = [
        {
            "id": r.id,
            "event_type": r.event_type,
            "severity": r.severity,
            "source": r.source,
            "detail": r.detail,
            "created_at": r.created_at,
        }
        for r in rel_events
        if r.severity == "critical"
    ][:20]

    # Market data freshness summary
    ticks = market_data_manager.latest_ticks
    status_counts = Counter(t.feed_status for t in ticks.values())
    now_ms = int(now.timestamp() * 1000)
    stale_count = sum(1 for t in ticks.values() if t.feed_status in ("STALE", "DISCONNECTED"))
    health = market_data_manager.health()

    alerts = []
    if not health.connected:
        alerts.append({"severity": "critical", "title": "Primary Crypto Feed Disconnected", "detail": health.last_error or "Not connected"})
    if not health.is_live_market_data:
        alerts.append({"severity": "warning", "title": "Crypto Running on Fallback", "detail": f"Provider: {health.provider_name}"})
    if rel_counts.get("api_failure", 0) > 0:
        alerts.append({"severity": "critical", "title": "API 5xx Failures Detected", "detail": f"{rel_counts['api_failure']} server error(s) logged"})
    if rel_counts.get("bot_error", 0) > 0:
        alerts.append({"severity": "warning", "title": "Bot Execution Errors", "detail": f"{rel_counts['bot_error']} error(s) logged"})

    feedbacks = list(
        (await db.execute(select(BetaFeedback).order_by(BetaFeedback.created_at.desc()).limit(30))).scalars().all()
    )

    return {
        "total_registered_users": total_users,
        "active_users": active_users,
        "dau": len(dau_users),
        "wau": len(wau_users),
        "first_trade_conversion_pct": first_trade_conv,
        "bot_creation_conversion_pct": bot_conv,
        "retention": {
            "day_1_users": len(funnel_users.get("user_returned_1d", set())),
            "day_7_users": len(funnel_users.get("user_returned_7d", set())),
            "day_14_users": len(funnel_users.get("user_returned_14d", set())),
        },
        "funnel": {k: len(v) for k, v in funnel_users.items()},
        "most_used_features": [{"feature": k, "count": v} for k, v in feature_counts.most_common(10)],
        "reliability": {
            "avg_response_ms": avg_resp_ms,
            "api_failures": rel_counts.get("api_failure", 0),
            "ws_disconnects": rel_counts.get("ws_disconnect", 0),
            "failed_orders": rel_counts.get("failed_order", 0),
            "bot_errors": rel_counts.get("bot_error", 0),
            "backtest_failures": rel_counts.get("backtest_failure", 0),
            "slow_responses": rel_counts.get("slow_response", 0),
            "market_data_provider": health.provider_name,
            "market_data_live": health.is_live_market_data,
            "market_data_age_ms": (now_ms - health.last_tick_ms) if health.last_tick_ms else None,
            "feed_status_counts": dict(status_counts),
            "stale_or_disconnected": stale_count,
        },
        "alerts": alerts,
        "critical_errors": critical_errors,
        "recent_feedback": [
            {
                "id": f.id,
                "category": f.category,
                "rating": f.rating,
                "message": f.message,
                "page": f.page,
                "device": f.device,
                "error_context": f.error_context,
                "created_at": f.created_at,
            }
            for f in feedbacks
        ],
    }


@router.get("/admin/access")
async def admin_get_beta_access(
    user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    cfg = await get_or_create_beta_access(db)
    invites = list((await db.execute(select(BetaInvite).order_by(BetaInvite.created_at.desc()))).scalars().all())
    await db.commit()
    return {
        "invite_only_enabled": cfg.invite_only_enabled,
        "max_beta_users": cfg.max_beta_users,
        "invites": [
            {
                "id": inv.id,
                "code": inv.code,
                "email": inv.email,
                "max_uses": inv.max_uses,
                "uses_count": inv.uses_count,
                "is_active": inv.is_active,
                "created_at": inv.created_at,
            }
            for inv in invites
        ],
    }


@router.patch("/admin/access")
async def admin_update_beta_access(
    payload: BetaAccessUpdateReq,
    user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    cfg = await get_or_create_beta_access(db)
    if payload.invite_only_enabled is not None:
        cfg.invite_only_enabled = payload.invite_only_enabled
    if payload.max_beta_users is not None:
        cfg.max_beta_users = payload.max_beta_users
    cfg.updated_at = datetime.now(timezone.utc)
    await record_admin_audit(db, user.id, user.username, "update_beta_access", "beta_config", "default", f"invite_only={cfg.invite_only_enabled}, max={cfg.max_beta_users}")
    await db.commit()
    return {"invite_only_enabled": cfg.invite_only_enabled, "max_beta_users": cfg.max_beta_users}


@router.post("/admin/invites")
async def admin_create_invite(
    payload: CreateInviteReq,
    user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    code = (payload.code or f"BETA-{secrets.token_hex(3).upper()}").strip().upper()
    dup = await db.execute(select(BetaInvite).where(BetaInvite.code == code))
    if dup.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Invite code already exists")
    inv = BetaInvite(
        code=code,
        email=payload.email.strip().lower() if payload.email else None,
        max_uses=payload.max_uses,
        created_by=user.username,
    )
    db.add(inv)
    await db.flush()
    await record_admin_audit(db, user.id, user.username, "create_invite", "invite", inv.id, f"code={inv.code}")
    await db.commit()
    await db.refresh(inv)
    return {
        "id": inv.id,
        "code": inv.code,
        "email": inv.email,
        "max_uses": inv.max_uses,
        "uses_count": inv.uses_count,
        "is_active": inv.is_active,
    }


@router.delete("/admin/invites/{invite_id}")
async def admin_revoke_invite(
    invite_id: str,
    user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(select(BetaInvite).where(BetaInvite.id == invite_id))
    inv = res.scalar_one_or_none()
    if not inv:
        raise HTTPException(status_code=404, detail="Invite not found")
    inv.is_active = False
    await record_admin_audit(db, user.id, user.username, "revoke_invite", "invite", inv.id, f"code={inv.code}")
    await db.commit()
    return {"status": "revoked", "id": invite_id}
