from typing import List, Optional
from fastapi import APIRouter, Body, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.database import get_db
from app.engine.execution import execution_engine
from app.engine.pnl import compute_position_metrics_at
from app.market_data.manager import market_data_manager
from app.models.account import TradingAccount
from app.models.position import Position
from app.models.user import User
from app.schemas.order import PositionCloseRequest, PositionResponse, PositionRiskUpdate
from app.schemas.trade import TradeResponse

router = APIRouter(prefix="/api/positions", tags=["positions"])


def _serialize_position(pos: Position) -> PositionResponse:
    tick = market_data_manager.get_latest_tick(pos.symbol)
    mark = tick.price if tick else pos.avg_entry_price
    upnl, upnl_pct, liq_price = compute_position_metrics_at(pos, mark)
    return PositionResponse(
        id=pos.id,
        account_id=pos.account_id,
        symbol=pos.symbol,
        asset_class=pos.asset_class,
        side=pos.side,
        quantity=pos.quantity,
        avg_entry_price=round(pos.avg_entry_price, 6),
        mark_price=round(mark, 6),
        leverage=pos.leverage,
        margin_used=round(pos.margin_used, 2),
        unrealized_pnl=round(upnl, 2),
        unrealized_pnl_pct=upnl_pct,
        realized_pnl=round(pos.realized_pnl, 2),
        total_fees=round(pos.total_fees, 2),
        stop_loss=pos.stop_loss,
        take_profit=pos.take_profit,
        trailing_stop_pct=pos.trailing_stop_pct,
        trailing_stop_price=pos.trailing_stop_price,
        liquidation_price=liq_price,
        strategy_tag=pos.strategy_tag,
        notes=pos.notes,
        opened_at=pos.opened_at,
        updated_at=pos.updated_at,
    )


@router.get("", response_model=List[PositionResponse])
async def list_positions(
    account_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    acc_res = await db.execute(
        select(TradingAccount).where(TradingAccount.id == account_id, TradingAccount.user_id == user.id)
    )
    if not acc_res.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Trading account not found")
    res = await db.execute(select(Position).where(Position.account_id == account_id))
    return [_serialize_position(p) for p in res.scalars().all()]


@router.patch("/{position_id}/risk", response_model=PositionResponse)
async def update_position_risk(
    position_id: str,
    payload: PositionRiskUpdate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(Position)
        .join(TradingAccount, Position.account_id == TradingAccount.id)
        .where(Position.id == position_id, TradingAccount.user_id == user.id)
    )
    pos = res.scalar_one_or_none()
    if not pos:
        raise HTTPException(status_code=404, detail="Position not found")

    pos.stop_loss = payload.stop_loss
    pos.take_profit = payload.take_profit
    pos.trailing_stop_pct = payload.trailing_stop_pct
    if payload.trailing_stop_pct is None:
        pos.trailing_stop_price = None
        pos.trailing_extreme_price = None
    else:
        tick = market_data_manager.get_latest_tick(pos.symbol)
        ref = tick.price if tick else pos.avg_entry_price
        ext, tsp = execution_engine._compute_initial_trailing_stop(
            pos.side, ref, payload.trailing_stop_pct
        )
        pos.trailing_extreme_price = ext
        pos.trailing_stop_price = tsp
    await db.commit()
    await db.refresh(pos)
    return _serialize_position(pos)


@router.post("/{position_id}/close", response_model=TradeResponse)
async def close_position(
    position_id: str,
    payload: Optional[PositionCloseRequest] = Body(default=None),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(Position)
        .join(TradingAccount, Position.account_id == TradingAccount.id)
        .where(Position.id == position_id, TradingAccount.user_id == user.id)
    )
    pos = res.scalar_one_or_none()
    if not pos:
        raise HTTPException(status_code=404, detail="Position not found")

    acc_res = await db.execute(select(TradingAccount).where(TradingAccount.id == pos.account_id))
    account = acc_res.scalar_one()
    qty = payload.quantity if payload else None
    return await execution_engine.close_position(db, account, pos, reason="MANUAL", close_quantity=qty)
