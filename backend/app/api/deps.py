import hmac
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import decode_access_token_payload
from app.models.account import TradingAccount
from app.models.user import User

bearer_scheme = HTTPBearer(auto_error=False)
AUTH_COOKIE_NAME = "apexpaper_session"
CSRF_COOKIE_NAME = "apexpaper_csrf"
CSRF_HEADER_NAME = "x-csrf-token"


async def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    raw_token: str | None = None
    using_cookie = False
    if credentials and credentials.credentials:
        raw_token = credentials.credentials
    else:
        cookie_tok = request.cookies.get(AUTH_COOKIE_NAME)
        if cookie_tok:
            raw_token = cookie_tok
            using_cookie = True

    if not raw_token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")

    if using_cookie and request.method.upper() in {"POST", "PUT", "PATCH", "DELETE"}:
        csrf_cookie = request.cookies.get(CSRF_COOKIE_NAME, "")
        csrf_header = request.headers.get(CSRF_HEADER_NAME, "")
        if not csrf_cookie or not csrf_header or not hmac.compare_digest(csrf_cookie, csrf_header):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="CSRF validation failed")

    payload = decode_access_token_payload(raw_token)
    if not payload:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token")

    user_id = payload["sub"]
    res = await db.execute(select(User).where(User.id == user_id))
    user = res.scalar_one_or_none()
    if not user or not user.is_active or user.beta_status in ("SUSPENDED", "REJECTED", "PENDING"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account inactive or beta access restricted")

    tok_tv = payload.get("tv")
    user_tv = getattr(user, "token_version", 1) or 1
    if tok_tv is not None and int(tok_tv) != int(user_tv):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session has been revoked")
    return user


async def require_admin(user: User = Depends(get_current_user)) -> User:
    if not (user.is_admin or user.role == "ADMIN"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin privileges required")
    return user


async def get_user_account(
    account_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TradingAccount:
    res = await db.execute(
        select(TradingAccount).where(
            TradingAccount.id == account_id,
            TradingAccount.user_id == user.id,
        )
    )
    account = res.scalar_one_or_none()
    if not account:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Trading account not found")
    return account
