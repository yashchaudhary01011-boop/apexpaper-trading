import uuid
from datetime import datetime, timezone
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.core.database import Base


class TradingAccount(Base):
    __tablename__ = "trading_accounts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False, default="Main Paper Account")
    currency: Mapped[str] = mapped_column(String(10), default="USD")

    initial_balance: Mapped[float] = mapped_column(Float, nullable=False, default=100000.0)
    balance: Mapped[float] = mapped_column(Float, nullable=False, default=100000.0)
    realized_pnl: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    total_fees_paid: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)

    # Risk & Drawdown tracking
    peak_equity: Mapped[float] = mapped_column(Float, nullable=False, default=100000.0)
    daily_start_equity: Mapped[float] = mapped_column(Float, nullable=False, default=100000.0)
    daily_loss_limit_pct: Mapped[float] = mapped_column(Float, nullable=False, default=5.0)
    max_drawdown_pct: Mapped[float] = mapped_column(Float, nullable=False, default=20.0)
    default_leverage: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    max_leverage: Mapped[float] = mapped_column(Float, nullable=False, default=20.0)
    is_trading_halted: Mapped[bool] = mapped_column(Boolean, default=False)
    halt_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)

    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    user = relationship("User", back_populates="accounts")
    orders = relationship("Order", back_populates="account", cascade="all, delete-orphan")
    positions = relationship("Position", back_populates="account", cascade="all, delete-orphan")
    trades = relationship("Trade", back_populates="account", cascade="all, delete-orphan")
