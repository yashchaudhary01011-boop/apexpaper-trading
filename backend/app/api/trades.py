from typing import List
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.account import TradingAccount
from app.models.trade import Trade
from app.models.user import User
from app.schemas.trade import TradeJournalUpdate, TradeResponse

router = APIRouter(prefix="/api/trades", tags=["trades"])


@router.get("", response_model=List[TradeResponse])
async def list_trades(
    account_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    acc_res = await db.execute(
        select(TradingAccount).where(TradingAccount.id == account_id, TradingAccount.user_id == user.id)
    )
    if not acc_res.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Trading account not found")

    res = await db.execute(
        select(Trade).where(Trade.account_id == account_id).order_by(Trade.closed_at.desc()).limit(500)
    )
    return list(res.scalars().all())


@router.patch("/{trade_id}/journal", response_model=TradeResponse)
async def update_trade_journal(
    trade_id: str,
    payload: TradeJournalUpdate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(Trade)
        .join(TradingAccount, Trade.account_id == TradingAccount.id)
        .where(Trade.id == trade_id, TradingAccount.user_id == user.id)
    )
    trade = res.scalar_one_or_none()
    if not trade:
        raise HTTPException(status_code=404, detail="Trade not found")

    if payload.strategy_tag is not None:
        trade.strategy_tag = payload.strategy_tag
    if payload.notes is not None:
        trade.notes = payload.notes
    if payload.rating is not None:
        trade.rating = payload.rating

    await db.commit()
    await db.refresh(trade)
    return trade
