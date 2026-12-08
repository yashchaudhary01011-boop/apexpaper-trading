from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.database import get_db
from app.core.monitoring import record_reliability_event
from app.core.rate_limit import rate_limit_orders
from app.engine.execution import execution_engine
from app.models.account import TradingAccount
from app.models.order import Order
from app.models.user import User
from app.schemas.order import OrderCreate, OrderResponse

router = APIRouter(prefix="/api/orders", tags=["orders"])


@router.post("", response_model=OrderResponse, dependencies=[Depends(rate_limit_orders)])
async def place_order(
    payload: OrderCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(TradingAccount).where(
            TradingAccount.id == payload.account_id,
            TradingAccount.user_id == user.id,
        )
    )
    account = res.scalar_one_or_none()
    if not account:
        raise HTTPException(status_code=404, detail="Trading account not found")
    try:
        return await execution_engine.submit_order(db, account, payload)
    except HTTPException as exc:
        await record_reliability_event("failed_order", "warning", payload.symbol, str(exc.detail))
        raise


@router.get("", response_model=List[OrderResponse])
async def list_orders(
    account_id: str,
    status: Optional[str] = Query(default=None),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    acc_res = await db.execute(
        select(TradingAccount).where(TradingAccount.id == account_id, TradingAccount.user_id == user.id)
    )
    if not acc_res.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Trading account not found")

    q = select(Order).where(Order.account_id == account_id).order_by(Order.created_at.desc()).limit(200)
    if status:
        q = q.where(Order.status == status.upper())
    res = await db.execute(q)
    return list(res.scalars().all())


@router.delete("/{order_id}", response_model=OrderResponse)
async def cancel_order(
    order_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(Order)
        .join(TradingAccount, Order.account_id == TradingAccount.id)
        .where(Order.id == order_id, TradingAccount.user_id == user.id)
    )
    order = res.scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    if order.status not in ("PENDING", "PARTIALLY_FILLED"):
        raise HTTPException(status_code=400, detail=f"Cannot cancel order in status {order.status}")

    order.status = "CANCELLED"
    order.remaining_quantity = 0.0
    await db.commit()
    await db.refresh(order)
    return order
