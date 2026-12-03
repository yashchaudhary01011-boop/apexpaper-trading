from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, Field


class TradeResponse(BaseModel):
    id: str
    account_id: str
    symbol: str
    asset_class: str
    side: str
    quantity: float
    entry_price: float
    exit_price: float
    leverage: float
    gross_pnl: float
    fees: float
    net_pnl: float
    return_pct: float
    r_multiple: Optional[float]
    initial_risk_usd: Optional[float]
    close_reason: str
    strategy_tag: Optional[str]
    notes: Optional[str]
    rating: Optional[int]
    opened_at: datetime
    closed_at: datetime

    model_config = {"from_attributes": True}


class TradeJournalUpdate(BaseModel):
    strategy_tag: Optional[str] = Field(default=None, max_length=64)
    notes: Optional[str] = Field(default=None, max_length=5000)
    rating: Optional[int] = Field(default=None, ge=1, le=5)


class EquityPoint(BaseModel):
    timestamp: str
    equity: float
    pnl: float
    drawdown_pct: float


class BreakdownItem(BaseModel):
    key: str
    trades: int
    wins: int
    win_rate: float
    net_pnl: float


class AnalyticsSummary(BaseModel):
    total_trades: int
    winning_trades: int
    losing_trades: int
    win_rate: float
    gross_profit: float
    gross_loss: float
    net_pnl: float
    total_fees: float
    profit_factor: float
    expectancy: float
    average_win: float
    average_loss: float
    average_r: Optional[float]
    max_drawdown_pct: float
    max_drawdown_usd: float
    best_trade_pnl: float
    worst_trade_pnl: float
    equity_curve: List[EquityPoint]
    by_symbol: List[BreakdownItem]
    by_strategy: List[BreakdownItem]
    by_side: List[BreakdownItem]
