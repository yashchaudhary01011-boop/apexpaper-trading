from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.database import get_db
from app.core.rate_limit import rate_limit_auth
from app.core.security import create_access_token, hash_password, verify_password
from app.models.account import TradingAccount
from app.models.user import User
from app.schemas.auth import TokenResponse, UserLogin, UserRegister, UserResponse

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/register", response_model=TokenResponse, dependencies=[Depends(rate_limit_auth)])
async def register(payload: UserRegister, db: AsyncSession = Depends(get_db)):
    dup = await db.execute(
        select(User).where(or_(User.email == payload.email, User.username == payload.username))
    )
    if dup.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Email or username already registered")

    user = User(
        email=payload.email,
        username=payload.username,
        hashed_password=hash_password(payload.password),
        is_admin=False,
    )
    db.add(user)
    await db.flush()

    default_acc = TradingAccount(
        user_id=user.id,
        name="Main Crypto Paper",
        initial_balance=100000.0,
        balance=100000.0,
        peak_equity=100000.0,
        daily_start_equity=100000.0,
    )
    db.add(default_acc)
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

    token = create_access_token(user.id)
    return TokenResponse(access_token=token, user=UserResponse.model_validate(user))


@router.post("/demo", response_model=TokenResponse, dependencies=[Depends(rate_limit_auth)])
async def demo_login(db: AsyncSession = Depends(get_db)):
    """Convenience endpoint for one-click Demo Trader login."""
    res = await db.execute(select(User).where(User.username == "demo_trader"))
    user = res.scalar_one_or_none()
    if not user:
        user = User(
            email="demo@apexpaper.local",
            username="demo_trader",
            hashed_password=hash_password("DemoTrader123!"),
            is_admin=True,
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
