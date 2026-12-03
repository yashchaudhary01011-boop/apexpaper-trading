from datetime import datetime
from typing import Literal, Optional
from pydantic import BaseModel, Field


class OrderCreate(BaseModel):
    account_id: str
    symbol: str = Field(min_length=2, max_length=32)
    side: Literal["BUY", "SELL"]
    order_type: Literal["MARKET", "LIMIT", "STOP", "STOP_LIMIT"]
    quantity: float = Field(gt=0)
    leverage: float = Field(default=1.0, ge=1.0, le=100.0)
    limit_price: Optional[float] = Field(default=None, gt=0)
    stop_price: Optional[float] = Field(default=None, gt=0)
    stop_loss: Optional[float] = Field(default=None, gt=0)
    take_profit: Optional[float] = Field(default=None, gt=0)
    trailing_stop_pct: Optional[float] = Field(default=None, gt=0, le=50.0)
    client_order_id: Optional[str] = Field(default=None, max_length=64)
    strategy_tag: Optional[str] = Field(default=None, max_length=64)
    notes: Optional[str] = Field(default=None, max_length=2000)


class PositionRiskUpdate(BaseModel):
    stop_loss: Optional[float] = Field(default=None, gt=0)
    take_profit: Optional[float] = Field(default=None, gt=0)
    trailing_stop_pct: Optional[float] = Field(default=None, gt=0, le=50.0)


class PositionCloseRequest(BaseModel):
    quantity: Optional[float] = Field(default=None, gt=0)


class OrderResponse(BaseModel):
    id: str
    account_id: str
    client_order_id: Optional[str]
    symbol: str
    asset_class: str
    side: str
    order_type: str
    status: str
    quantity: float
    filled_quantity: float
    remaining_quantity: float
    leverage: float
    limit_price: Optional[float]
    stop_price: Optional[float]
    is_triggered: bool = False
    avg_fill_price: Optional[float]
    stop_loss: Optional[float]
    take_profit: Optional[float]
    trailing_stop_pct: Optional[float]
    fee_paid: float
    slippage_cost: float
    spread_cost: float
    simulated_latency_ms: int
    reject_reason: Optional[str]
    strategy_tag: Optional[str]
    notes: Optional[str]
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class PositionResponse(BaseModel):
    id: str
    account_id: str
    symbol: str
    asset_class: str
    side: str
    quantity: float
    avg_entry_price: float
    mark_price: float
    leverage: float
    margin_used: float
    unrealized_pnl: float
    unrealized_pnl_pct: float
    realized_pnl: float
    total_fees: float
    stop_loss: Optional[float]
    take_profit: Optional[float]
    trailing_stop_pct: Optional[float]
    trailing_stop_price: Optional[float]
    liquidation_price: Optional[float]
    strategy_tag: Optional[str]
    notes: Optional[str]
    opened_at: datetime
    updated_at: datetime
