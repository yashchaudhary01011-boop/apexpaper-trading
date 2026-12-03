from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field


class SimulatorConfigResponse(BaseModel):
    id: int
    maker_fee_bps: float
    taker_fee_bps: float
    default_spread_bps: float
    base_slippage_bps: float
    volatility_slippage_factor: float
    simulated_latency_ms: int
    enable_partial_fills: bool
    partial_fill_notional_threshold: float
    partial_fill_ratio: float
    stale_feed_threshold_ms: int
    reject_on_stale_feed: bool
    maintenance_margin_pct: float
    mcx_premium_pct: float = 15.3
    active_provider: str
    updated_at: datetime

    model_config = {"from_attributes": True}


class SimulatorConfigUpdate(BaseModel):
    maker_fee_bps: Optional[float] = Field(default=None, ge=0, le=500)
    taker_fee_bps: Optional[float] = Field(default=None, ge=0, le=500)
    default_spread_bps: Optional[float] = Field(default=None, ge=0, le=500)
    base_slippage_bps: Optional[float] = Field(default=None, ge=0, le=500)
    volatility_slippage_factor: Optional[float] = Field(default=None, ge=0, le=10)
    simulated_latency_ms: Optional[int] = Field(default=None, ge=0, le=5000)
    enable_partial_fills: Optional[bool] = None
    partial_fill_notional_threshold: Optional[float] = Field(default=None, gt=0)
    partial_fill_ratio: Optional[float] = Field(default=None, gt=0.05, le=1.0)
    stale_feed_threshold_ms: Optional[int] = Field(default=None, ge=1000, le=120000)
    reject_on_stale_feed: Optional[bool] = None
    maintenance_margin_pct: Optional[float] = Field(default=None, ge=0.5, le=50.0)
    mcx_premium_pct: Optional[float] = Field(default=None, ge=0.0, le=50.0)
