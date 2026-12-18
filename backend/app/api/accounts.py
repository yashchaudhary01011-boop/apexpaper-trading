from typing import List
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.database import get_db
from app.engine.pnl import compute_account_metrics
from app.market_data.manager import market_data_manager
from app.models.account import TradingAccount
from app.models.order import Order
from app.models.position import Position
from app.models.trade import Trade
from app.models.user import User
from app.schemas.account import AccountCreate, AccountReset, AccountResponse, AccountUpdate

router = APIRouter(prefix="/api/accounts", tags=["accounts"])


def _serialize_account_with_positions(acc: TradingAccount, positions: List[Position]) -> AccountResponse:
    m = compute_account_metrics(acc, positions, market_data_manager.latest_ticks)
    return AccountResponse(
        id=acc.id,
        user_id=acc.user_id,
        name=acc.name,
        currency=acc.currency,
        initial_balance=acc.initial_balance,
        balance=round(acc.balance, 2),
        equity=m["equity"],
        unrealized_pnl=m["unrealized_pnl"],
        realized_pnl=round(acc.realized_pnl, 2),
        total_fees_paid=round(acc.total_fees_paid, 2),
        margin_used=m["margin_used"],
        buying_power=m["buying_power"],
        peak_equity=m["peak_equity"],
        drawdown_pct=m["drawdown_pct"],
        daily_pnl=m["daily_pnl"],
        daily_pnl_pct=m["daily_pnl_pct"],
        daily_loss_limit_pct=acc.daily_loss_limit_pct,
        max_drawdown_pct=acc.max_drawdown_pct,
        default_leverage=acc.default_leverage,
        max_leverage=acc.max_leverage,
        is_trading_halted=acc.is_trading_halted,
        halt_reason=acc.halt_reason,
        created_at=acc.created_at,
    )


async def _serialize_account(db: AsyncSession, acc: TradingAccount) -> AccountResponse:
    pos_res = await db.execute(select(Position).where(Position.account_id == acc.id))
    return _serialize_account_with_positions(acc, list(pos_res.scalars().all()))


@router.get("", response_model=List[AccountResponse])
async def list_accounts(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    res = await db.execute(
        select(TradingAccount).where(TradingAccount.user_id == user.id).order_by(TradingAccount.created_at)
    )
    accounts = list(res.scalars().all())
    if not accounts:
        return []
    acc_ids = [a.id for a in accounts]
    pos_res = await db.execute(select(Position).where(Position.account_id.in_(acc_ids)))
    pos_by_acc: dict[str, List[Position]] = {aid: [] for aid in acc_ids}
    for p in pos_res.scalars().all():
        pos_by_acc.setdefault(p.account_id, []).append(p)
    return [_serialize_account_with_positions(a, pos_by_acc.get(a.id, [])) for a in accounts]


@router.post("", response_model=AccountResponse)
async def create_account(
    payload: AccountCreate, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
):
    acc = TradingAccount(
        user_id=user.id,
        name=payload.name,
        initial_balance=payload.initial_balance,
        balance=payload.initial_balance,
        peak_equity=payload.initial_balance,
        daily_start_equity=payload.initial_balance,
        daily_loss_limit_pct=payload.daily_loss_limit_pct,
        max_drawdown_pct=payload.max_drawdown_pct,
        default_leverage=payload.default_leverage,
        max_leverage=payload.max_leverage,
    )
    db.add(acc)
    await db.commit()
    await db.refresh(acc)
    return await _serialize_account(db, acc)


@router.patch("/{account_id}", response_model=AccountResponse)
async def update_account(
    account_id: str,
    payload: AccountUpdate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(TradingAccount).where(TradingAccount.id == account_id, TradingAccount.user_id == user.id)
    )
    acc = res.scalar_one_or_none()
    if not acc:
        raise HTTPException(status_code=404, detail="Account not found")

    if payload.name is not None:
        acc.name = payload.name
    if payload.daily_loss_limit_pct is not None:
        acc.daily_loss_limit_pct = payload.daily_loss_limit_pct
    if payload.max_drawdown_pct is not None:
        acc.max_drawdown_pct = payload.max_drawdown_pct
    if payload.default_leverage is not None:
        acc.default_leverage = payload.default_leverage
    if payload.is_trading_halted is not None:
        if not payload.is_trading_halted and acc.is_trading_halted:
            from app.engine.risk import evaluate_account_risk

            pos_res = await db.execute(select(Position).where(Position.account_id == acc.id))
            positions = list(pos_res.scalars().all())
            prev_halt = acc.is_trading_halted
            acc.is_trading_halted = False
            breached, reason = evaluate_account_risk(acc, positions, market_data_manager.latest_ticks)
            if breached:
                acc.is_trading_halted = prev_halt
                raise HTTPException(
                    status_code=400,
                    detail=f"Cannot resume trading while risk limit is breached: {reason}",
                )
            acc.halt_reason = None
        else:
            acc.is_trading_halted = payload.is_trading_halted

    await db.commit()
    await db.refresh(acc)
    return await _serialize_account(db, acc)


@router.post("/{account_id}/reset", response_model=AccountResponse)
async def reset_account(
    account_id: str,
    payload: AccountReset,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(TradingAccount).where(TradingAccount.id == account_id, TradingAccount.user_id == user.id)
    )
    acc = res.scalar_one_or_none()
    if not acc:
        raise HTTPException(status_code=404, detail="Account not found")

    new_bal = payload.starting_balance or acc.initial_balance
    await db.execute(delete(Position).where(Position.account_id == acc.id))
    await db.execute(delete(Order).where(Order.account_id == acc.id))
    await db.execute(delete(Trade).where(Trade.account_id == acc.id))

    acc.initial_balance = new_bal
    acc.balance = new_bal
    acc.realized_pnl = 0.0
    acc.total_fees_paid = 0.0
    acc.peak_equity = new_bal
    acc.daily_start_equity = new_bal
    acc.is_trading_halted = False
    acc.halt_reason = None

    await db.commit()
    await db.refresh(acc)
    return await _serialize_account(db, acc)
