import json
import re
from typing import Any, Dict, Optional
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import AsyncSessionLocal
from app.models.beta import AdminAuditLog, BetaAccessConfig, ProductEvent, ReliabilityEvent

_SECRET_RE = re.compile(r"(password|passwd|secret|bearer|token|authorization)\s*[:=]\s*\S+", re.IGNORECASE)


def sanitize_text(text: str, max_len: int = 1000) -> str:
    """Strip potential passwords/tokens from feedback or error context."""
    cleaned = _SECRET_RE.sub(r"\1=[REDACTED]", text or "")
    return cleaned[:max_len]


async def get_or_create_beta_access(db: AsyncSession) -> BetaAccessConfig:
    res = await db.execute(select(BetaAccessConfig).where(BetaAccessConfig.id == "default"))
    cfg = res.scalar_one_or_none()
    if not cfg:
        cfg = BetaAccessConfig(id="default", invite_only_enabled=False, max_beta_users=50)
        db.add(cfg)
        await db.flush()
    return cfg


async def record_product_event(
    db: AsyncSession,
    user_id: str,
    event_name: str,
    properties: Optional[Dict[str, Any]] = None,
    dedup_once: bool = False,
    object_id: Optional[str] = None,
) -> None:
    try:
        if dedup_once:
            existing = await db.execute(
                select(ProductEvent.id)
                .where(ProductEvent.user_id == user_id, ProductEvent.event_name == event_name)
                .limit(1)
            )
            if existing.scalar_one_or_none():
                return
        ev = ProductEvent(
            user_id=user_id,
            event_name=event_name,
            object_id=object_id[:64] if object_id else None,
            properties_json=json.dumps(properties or {}),
        )
        db.add(ev)
        await db.flush()
    except Exception:
        pass


async def record_admin_audit(
    db: AsyncSession,
    admin_user_id: str,
    admin_username: str,
    action: str,
    target_type: str = "user",
    target_id: str = "",
    detail: str = "",
) -> None:
    try:
        db.add(
            AdminAuditLog(
                admin_user_id=admin_user_id,
                admin_username=admin_username,
                action=action,
                target_type=target_type,
                target_id=str(target_id)[:64],
                detail=sanitize_text(detail, 500),
            )
        )
        await db.flush()
    except Exception:
        pass


async def record_reliability_event(
    event_type: str,
    severity: str = "warning",
    source: str = "",
    detail: str = "",
    latency_ms: Optional[float] = None,
) -> None:
    try:
        async with AsyncSessionLocal() as db:
            db.add(
                ReliabilityEvent(
                    event_type=event_type,
                    severity=severity,
                    source=source[:120],
                    detail=sanitize_text(detail, 500),
                    latency_ms=latency_ms,
                )
            )
            await db.commit()
    except Exception:
        pass
