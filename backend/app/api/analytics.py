from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.account import TradingAccount
from app.models.apexpilot import BacktestRun, TradingBot
from app.models.trade import Trade
from app.models.user import User
from app.schemas.trade import AnalyticsSummary
from app.services.analytics import compute_advanced_analytics, compute_analytics, export_analytics_csv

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


@router.get("/{account_id}/advanced")
async def get_advanced_analytics(
    account_id: str,
    start_date: Optional[str] = Query(default=None),
    end_date: Optional[str] = Query(default=None),
    symbol: Optional[str] = Query(default=None),
    strategy: Optional[str] = Query(default=None),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    acc_res = await db.execute(
        select(TradingAccount).where(TradingAccount.id == account_id, TradingAccount.user_id == user.id)
    )
    account = acc_res.scalar_one_or_none()
    if not account:
        raise HTTPException(status_code=404, detail="Trading account not found")

    trades = list((await db.execute(select(Trade).where(Trade.account_id == account_id))).scalars().all())
    bots = list((await db.execute(select(TradingBot).where(TradingBot.user_id == user.id, TradingBot.account_id == account_id))).scalars().all())
    backtests = list(
        (
            await db.execute(
                select(BacktestRun)
                .where(BacktestRun.user_id == user.id)
                .order_by(BacktestRun.created_at.desc())
                .limit(10)
            )
        )
        .scalars()
        .all()
    )
    return compute_advanced_analytics(
        account,
        trades,
        bots=bots,
        backtests=backtests,
        start_date=start_date,
        end_date=end_date,
        symbol_filter=symbol,
        strategy_filter=strategy,
    )


@router.get("/{account_id}/export-csv")
async def export_account_analytics_csv(
    account_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    acc_res = await db.execute(
        select(TradingAccount).where(TradingAccount.id == account_id, TradingAccount.user_id == user.id)
    )
    if not acc_res.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Trading account not found")

    trades = list((await db.execute(select(Trade).where(Trade.account_id == account_id))).scalars().all())
    csv_text = export_analytics_csv(trades)
    return Response(
        content=csv_text,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="apexpaper_analytics_{account_id[:8]}.csv"'},
    )
