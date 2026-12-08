from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.database import get_db
from app.core.monitoring import get_or_create_beta_access, record_product_event
from app.core.rate_limit import rate_limit_auth
from app.core.security import create_access_token, hash_password, verify_password
from app.models.account import TradingAccount
from app.models.beta import BetaInvite
from app.models.user import User
from app.schemas.auth import TokenResponse, UserLogin, UserRegister, UserResponse

router = APIRouter(prefix="/api/auth", tags=["auth"])


async def _track_return_milestones(db: AsyncSession, user: User) -> None:
    now = datetime.now(timezone.utc)
    created = user.created_at.replace(tzinfo=timezone.utc) if user.created_at.tzinfo is None else user.created_at
    days = (now - created).total_seconds() / 86400.0
    if days >= 1.0:
        await record_product_event(db, user.id, "user_returned_1d", dedup_once=True)
    if days >= 7.0:
        await record_product_event(db, user.id, "user_returned_7d", dedup_once=True)
    if days >= 14.0:
        await record_product_event(db, user.id, "user_returned_14d", dedup_once=True)


@router.post("/register", response_model=TokenResponse, dependencies=[Depends(rate_limit_auth)])
async def register(payload: UserRegister, db: AsyncSession = Depends(get_db)):
    beta_cfg = await get_or_create_beta_access(db)
    total_users = (await db.execute(select(func.count(User.id)))).scalar_one() or 0
    if total_users >= beta_cfg.max_beta_users:
        raise HTTPException(status_code=403, detail="Closed beta capacity reached. Contact support for access.")

    invite_obj = None
    if beta_cfg.invite_only_enabled:
        code = (payload.invite_code or "").strip().upper()
        if not code:
            raise HTTPException(status_code=403, detail="Closed beta is invite-only. Please provide an invite code.")
        inv_res = await db.execute(select(BetaInvite).where(BetaInvite.code == code, BetaInvite.is_active == True))
        invite_obj = inv_res.scalar_one_or_none()
        if not invite_obj or invite_obj.uses_count >= invite_obj.max_uses:
            raise HTTPException(status_code=403, detail="Invalid or exhausted beta invite code.")
        if invite_obj.email and invite_obj.email.lower() != payload.email.lower():
            raise HTTPException(status_code=403, detail="Invite code is reserved for a different email address.")

    dup = await db.execute(
        select(User).where(or_(User.email == payload.email, User.username == payload.username))
    )
    if dup.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Email or username already registered")

    settings = get_settings()
    is_founder = bool(settings.FOUNDER_EMAIL and payload.email.lower() == settings.FOUNDER_EMAIL.lower())
    user = User(
        email=payload.email,
        username=payload.username,
        hashed_password=hash_password(payload.password),
        is_admin=is_founder,
        role="ADMIN" if is_founder else "USER",
        beta_status="APPROVED",
    )
    db.add(user)
    await db.flush()

    if invite_obj:
        invite_obj.uses_count += 1

    default_acc = TradingAccount(
        user_id=user.id,
        name="Main Crypto Paper",
        initial_balance=100000.0,
        balance=100000.0,
        peak_equity=100000.0,
        daily_start_equity=100000.0,
    )
    db.add(default_acc)
    await record_product_event(db, user.id, "signup_completed", dedup_once=True)
    await db.commit()
    await db.refresh(user)

    token = create_access_token(user.id)
    return TokenResponse(access_token=token, user=UserResponse.model_validate(user))


@router.post("/login", response_model=TokenResponse, dependencies=[Depends(rate_limit_auth)])
async def login(payload: UserLogin, db: AsyncSession = Depends(get_db)):
    res = await db.execute(
        select(User).where(
            or_(User.email == payload.username_or_email, User.username == payload.username_or_email)
        )
    )
    user = res.scalar_one_or_none()
    if not user or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")
    if not user.is_active or user.beta_status in ("SUSPENDED", "REJECTED", "PENDING"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=f"Account access is {user.beta_status}")

    await record_product_event(db, user.id, "login_completed")
    await _track_return_milestones(db, user)
    await db.commit()

    token = create_access_token(user.id)
    return TokenResponse(access_token=token, user=UserResponse.model_validate(user))


@router.post("/demo", response_model=TokenResponse, dependencies=[Depends(rate_limit_auth)])
async def demo_login(db: AsyncSession = Depends(get_db)):
    """Convenience endpoint for one-click Demo Trader login."""
    res = await db.execute(select(User).where(User.username == "demo_trader"))
    user = res.scalar_one_or_none()
    created_demo = False
    if not user:
        created_demo = True
        user = User(
            email="demo@apexpaper.local",
            username="demo_trader",
            hashed_password=hash_password("DemoTrader123!"),
            is_admin=False,
            role="USER",
            beta_status="APPROVED",
        )
        db.add(user)
        await db.flush()
        db.add(
            TradingAccount(
                user_id=user.id,
                name="Main Crypto Paper ($100k)",
                initial_balance=100000.0,
                balance=100000.0,
                peak_equity=100000.0,
                daily_start_equity=100000.0,
            )
        )
        await db.commit()
        await db.refresh(user)
    elif user.is_admin or user.role == "ADMIN":
        # Strictly revoke ADMIN privileges from shared demo_trader account
        user.is_admin = False
        user.role = "USER"
        await db.commit()
        await db.refresh(user)

    if created_demo:
        await record_product_event(db, user.id, "demo_account_created", dedup_once=True)
    await record_product_event(db, user.id, "login_completed")
    await db.commit()

    token = create_access_token(user.id)
    return TokenResponse(access_token=token, user=UserResponse.model_validate(user))


@router.get("/me", response_model=UserResponse)
async def me(user: User = Depends(get_current_user)):
    return user


@router.delete("/me")
async def delete_my_account(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """Delete the authenticated user and all associated paper accounts/orders/trades (Play Store compliance)."""
    await db.delete(user)
    await db.commit()
    return {"status": "deleted", "user_id": user.id}
