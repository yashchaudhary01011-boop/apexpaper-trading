from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field


class AccountCreate(BaseModel):
    name: str = Field(default="Paper Account", min_length=1, max_length=100)
    initial_balance: float = Field(default=100000.0, gt=0, le=100000000)
    daily_loss_limit_pct: float = Field(default=5.0, gt=0, le=100)
    max_drawdown_pct: float = Field(default=20.0, gt=0, le=100)
    default_leverage: float = Field(default=1.0, ge=1.0, le=50.0)
    max_leverage: float = Field(default=20.0, ge=1.0, le=100.0)


class AccountUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=100)
    daily_loss_limit_pct: Optional[float] = Field(default=None, gt=0, le=100)
    max_drawdown_pct: Optional[float] = Field(default=None, gt=0, le=100)
    default_leverage: Optional[float] = Field(default=None, ge=1.0, le=50.0)
    is_trading_halted: Optional[bool] = None


class AccountReset(BaseModel):
    starting_balance: Optional[float] = Field(default=None, gt=0, le=100000000)


class AccountResponse(BaseModel):
    id: str
    user_id: str
    name: str
    currency: str
    initial_balance: float
    balance: float
    equity: float
    unrealized_pnl: float
    realized_pnl: float
    total_fees_paid: float
    margin_used: float
    buying_power: float
    peak_equity: float
    drawdown_pct: float
    daily_pnl: float
    daily_pnl_pct: float
    daily_loss_limit_pct: float
    max_drawdown_pct: float
    default_leverage: float
    max_leverage: float
    is_trading_halted: bool
    halt_reason: Optional[str]
    created_at: datetime

    model_config = {"from_attributes": True}
