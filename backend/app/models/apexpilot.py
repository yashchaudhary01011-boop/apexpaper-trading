import uuid
from datetime import datetime, timezone
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column
from app.core.database import Base


class Strategy(Base):
    __tablename__ = "apexpilot_strategies"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    source_prompt: Mapped[str | None] = mapped_column(Text, nullable=True)
    dna_hash: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1)
    dsl_version: Mapped[str] = mapped_column(String(16), default="2.0")
    author_mode: Mapped[str] = mapped_column(String(24), default="AI_ARCHITECT")
    approval_status: Mapped[str] = mapped_column(String(24), index=True, default="DRAFT")
    approved_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    config_json: Mapped[str] = mapped_column(Text, nullable=False)
    dsl_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    visual_graph_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    explanation_en: Mapped[str] = mapped_column(Text, default="")
    explanation_hi: Mapped[str] = mapped_column(Text, default="")
    is_prebuilt_clone: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )


class StrategyVersion(Base):
    __tablename__ = "apexpilot_strategy_versions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    strategy_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("apexpilot_strategies.id", ondelete="CASCADE"), index=True, nullable=False
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    dna_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    approval_status: Mapped[str] = mapped_column(String(24), default="DRAFT")
    config_json: Mapped[str] = mapped_column(Text, nullable=False)
    dsl_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    visual_graph_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    change_note: Mapped[str] = mapped_column(String(255), default="Initial version")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )


class BacktestRun(Base):
    __tablename__ = "apexpilot_backtests"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), index=True, nullable=False)
    strategy_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("apexpilot_strategies.id", ondelete="CASCADE"), index=True, nullable=False
    )
    strategy_version: Mapped[int] = mapped_column(Integer, default=1)
    timeframe: Mapped[str] = mapped_column(String(10), default="15m")
    symbols_json: Mapped[str] = mapped_column(Text, nullable=False)
    params_json: Mapped[str] = mapped_column(Text, nullable=False)
    metrics_json: Mapped[str] = mapped_column(Text, nullable=False)
    robustness_json: Mapped[str] = mapped_column(Text, nullable=False)
    equity_curve_json: Mapped[str] = mapped_column(Text, nullable=False)
    trades_json: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(24), index=True, default="COMPLETED")
    progress_pct: Mapped[int] = mapped_column(Integer, default=100)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    data_coverage_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    analytics_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )


class TradingBot(Base):
    __tablename__ = "apexpilot_bots"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), index=True, nullable=False)
    account_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("trading_accounts.id", ondelete="CASCADE"), index=True, nullable=False
    )
    strategy_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("apexpilot_strategies.id", ondelete="CASCADE"), index=True, nullable=False
    )
    strategy_version: Mapped[int] = mapped_column(Integer, default=1)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), index=True, default="PAUSED"
    )  # ACTIVE | PAUSED | STOPPED | HALTED
    pairs_mode: Mapped[str] = mapped_column(String(20), default="SPECIFIC")  # SPECIFIC | ALL_COMPATIBLE
    symbols_json: Mapped[str] = mapped_column(Text, nullable=False, default='["BTC-USD"]')
    per_pair_overrides_json: Mapped[str] = mapped_column(Text, default="{}")
    timeframe: Mapped[str] = mapped_column(String(10), default="15m")
    risk_config_json: Mapped[str] = mapped_column(Text, nullable=False)
    stats_json: Mapped[str] = mapped_column(Text, nullable=False)
    halt_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    last_evaluated_bar_json: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )


class BotSignal(Base):
    __tablename__ = "apexpilot_signals"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    bot_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("apexpilot_bots.id", ondelete="CASCADE"), index=True, nullable=False
    )
    user_id: Mapped[str] = mapped_column(String(36), index=True, nullable=False)
    bot_name: Mapped[str] = mapped_column(String(120), nullable=False)
    strategy_name: Mapped[str] = mapped_column(String(120), nullable=False)
    symbol: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    timeframe: Mapped[str] = mapped_column(String(10), nullable=False)
    side: Mapped[str] = mapped_column(String(10), nullable=False)  # BUY | SELL
    action: Mapped[str] = mapped_column(String(20), nullable=False)  # EXECUTED | SKIPPED | REJECTED
    price: Mapped[float] = mapped_column(Float, nullable=False)
    stop_loss: Mapped[float | None] = mapped_column(Float, nullable=True)
    take_profit: Mapped[float | None] = mapped_column(Float, nullable=True)
    risk_reward: Mapped[float | None] = mapped_column(Float, nullable=True)
    reason_text: Mapped[str] = mapped_column(Text, nullable=False)
    satisfied_conditions_json: Mapped[str] = mapped_column(Text, default="[]")
    indicator_values_json: Mapped[str] = mapped_column(Text, default="{}")
    order_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    bar_time: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True
    )


class BotNotification(Base):
    __tablename__ = "apexpilot_notifications"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Mapped[str] = mapped_column(String(36), index=True, nullable=False)
    bot_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    event_type: Mapped[str] = mapped_column(String(32), nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    dedup_key: Mapped[str | None] = mapped_column(String(128), index=True, nullable=True)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True
    )


class StrategyApproval(Base):
    __tablename__ = "apexpilot_strategy_approvals"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    strategy_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("apexpilot_strategies.id", ondelete="CASCADE"), index=True, nullable=False
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), index=True, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="APPROVED")
    dna_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    note: Mapped[str] = mapped_column(String(255), default="Approved by user")
    approved_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )


class RiskEvent(Base):
    __tablename__ = "apexpilot_risk_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), index=True, nullable=False)
    account_id: Mapped[str | None] = mapped_column(String(36), index=True, nullable=True)
    bot_id: Mapped[str | None] = mapped_column(String(36), index=True, nullable=True)
    event_type: Mapped[str] = mapped_column(String(48), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), default="WARNING")
    symbol: Mapped[str | None] = mapped_column(String(32), nullable=True)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    details_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True
    )


class CopilotMessage(Base):
    __tablename__ = "apexpilot_copilot_messages"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), index=True, nullable=False)
    bot_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    role: Mapped[str] = mapped_column(String(16), nullable=False)  # user | assistant
    text: Mapped[str] = mapped_column(Text, nullable=False)
    facts_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    data_sources_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True
    )


class AIRecommendation(Base):
    __tablename__ = "apexpilot_ai_recommendations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), index=True, nullable=False)
    strategy_id: Mapped[str | None] = mapped_column(String(36), index=True, nullable=True)
    bot_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    rationale: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    suggested_patch_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(24), default="PENDING", index=True)  # PENDING | ACCEPTED | REJECTED
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True
    )
