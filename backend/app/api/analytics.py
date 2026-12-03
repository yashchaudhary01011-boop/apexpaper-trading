from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.account import TradingAccount
from app.models.trade import Trade
from app.models.user import User
from app.schemas.trade import AnalyticsSummary
from app.services.analytics import compute_analytics

router = APIRouter(prefix="/api/analytics", tags=["analytics"])


@router.get("/{account_id}", response_model=AnalyticsSummary)
async def get_account_analytics(
    account_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    acc_res = await db.execute(
        select(TradingAccount).where(TradingAccount.id == account_id, TradingAccount.user_id == user.id)
    )
    account = acc_res.scalar_one_or_none()
    if not account:
        raise HTTPException(status_code=404, detail="Trading account not found")

    res = await db.execute(select(Trade).where(Trade.account_id == account_id))
    trades = list(res.scalars().all())
    return compute_analytics(account, trades)
