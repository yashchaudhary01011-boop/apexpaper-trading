from datetime import datetime, timezone
from sqlalchemy import Boolean, DateTime, Float, Integer, String
from sqlalchemy.orm import Mapped, mapped_column
from app.core.database import Base


class SimulatorConfig(Base):
    """Global simulator execution & risk parameters configurable via Admin/Settings."""

    __tablename__ = "simulator_configs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    maker_fee_bps: Mapped[float] = mapped_column(Float, default=2.0)  # 0.02%
    taker_fee_bps: Mapped[float] = mapped_column(Float, default=5.0)  # 0.05%
    default_spread_bps: Mapped[float] = mapped_column(Float, default=2.0)  # 0.02%
    base_slippage_bps: Mapped[float] = mapped_column(Float, default=1.5)  # 0.015%
    volatility_slippage_factor: Mapped[float] = mapped_column(Float, default=0.5)
    simulated_latency_ms: Mapped[int] = mapped_column(Integer, default=45)

    enable_partial_fills: Mapped[bool] = mapped_column(Boolean, default=True)
    partial_fill_notional_threshold: Mapped[float] = mapped_column(Float, default=50000.0)
    partial_fill_ratio: Mapped[float] = mapped_column(Float, default=0.6)

    stale_feed_threshold_ms: Mapped[int] = mapped_column(Integer, default=15000)
    reject_on_stale_feed: Mapped[bool] = mapped_column(Boolean, default=True)
    maintenance_margin_pct: Mapped[float] = mapped_column(Float, default=5.0)
    mcx_premium_pct: Mapped[float] = mapped_column(Float, default=15.3)

    active_provider: Mapped[str] = mapped_column(String(32), default="binance")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )
