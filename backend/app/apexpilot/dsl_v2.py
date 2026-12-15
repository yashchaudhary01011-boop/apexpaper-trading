"""Strategy DSL v2.0 — Versioned Pydantic specification, V1 upcaster, and deterministic compiler."""
from typing import Any, Dict, List, Literal, Optional, Union
from pydantic import BaseModel, Field

from app.apexpilot.rule_engine import compute_strategy_dna


VALID_TIMEFRAMES = ("1m", "5m", "15m", "1h", "4h", "1d")
VALID_OPERATORS = (">", "<", ">=", "<=", "==", "crosses_above", "crosses_below")
STRATEGY_LIFECYCLE_STATUSES = (
    "DRAFT",
    "VALIDATING",
    "VALIDATED",
    "PENDING_APPROVAL",
    "APPROVED",
    "READY_FOR_BACKTEST",
)


class DSLMetadata(BaseModel):
    strategy_id: Optional[str] = None
    name: str = Field(min_length=2, max_length=120)
    description: str = ""
    author_mode: Literal["AI_ARCHITECT", "VISUAL", "INDICATOR", "CODE_LAB"] = "AI_ARCHITECT"
    tags: List[str] = Field(default_factory=list)
    dna_hash: Optional[str] = None


class DSLIndicatorSpec(BaseModel):
    id: str
    type: str
    params: Dict[str, Any] = Field(default_factory=dict)


class DSLCondition(BaseModel):
    left: Union[str, float, int]
    op: str
    right: Union[str, float, int]
    label: Optional[str] = None


class DSLConditionGroup(BaseModel):
    logic: Literal["AND", "OR"] = "AND"
    conditions: List[Union[DSLCondition, "DSLConditionGroup"]] = Field(default_factory=list)


DSLConditionGroup.model_rebuild()


class DSLHigherTimeframeConfig(BaseModel):
    timeframe: str = "1h"
    logic: str = "AND"
    long_conditions: List[Union[DSLCondition, DSLConditionGroup]] = Field(default_factory=list)
    short_conditions: List[Union[DSLCondition, DSLConditionGroup]] = Field(default_factory=list)
    indicators: List[DSLIndicatorSpec] = Field(default_factory=list)


class DSLMarketScope(BaseModel):
    market: str = "MULTI_ASSET"
    instruments: List[str] = Field(default_factory=lambda: ["BTC-USD"])
    entry_timeframe: str = "15m"
    higher_timeframe_filter: Optional[str] = None
    htf_rules: Optional[List[DSLHigherTimeframeConfig]] = None
    session: str = "24/7"


class DSLEntryRules(BaseModel):
    direction: Literal["BOTH", "LONG", "SHORT"] = "BOTH"
    long_logic: str = "AND"
    long_conditions: List[Union[DSLCondition, DSLConditionGroup]] = Field(default_factory=list)
    short_logic: str = "AND"
    short_conditions: List[Union[DSLCondition, DSLConditionGroup]] = Field(default_factory=list)


class DSLStopLoss(BaseModel):
    type: Literal["PERCENT", "ATR", "FIXED"] = "PERCENT"
    value: float = 1.5
    atr_period: int = 14
    atr_multiplier: float = 1.5
    dynamic_atr: bool = False


class DSLTakeProfitTarget(BaseModel):
    tp_pct: float
    close_pct: float


class DSLTakeProfit(BaseModel):
    type: Literal["PERCENT", "RR_MULTIPLE", "ATR"] = "PERCENT"
    value: float = 3.0


class DSLExitRules(BaseModel):
    signal_exit_enabled: bool = True
    long_exit_conditions: List[DSLCondition] = Field(default_factory=list)
    short_exit_conditions: List[DSLCondition] = Field(default_factory=list)
    stop_loss: DSLStopLoss = Field(default_factory=DSLStopLoss)
    take_profit: DSLTakeProfit = Field(default_factory=DSLTakeProfit)
    targets: Optional[List[DSLTakeProfitTarget]] = None
    trailing_stop_pct: Optional[float] = None


class DSLPositionSizing(BaseModel):
    mode: Literal["RISK_PERCENT", "FIXED_NOTIONAL", "FIXED_QTY"] = "RISK_PERCENT"
    risk_per_trade_pct: float = 1.0
    max_leverage: float = 5.0


class DSLRiskConstraints(BaseModel):
    max_open_positions: int = 5
    max_daily_trades: int = 20
    max_spread_bps: float = 35.0
    cooldown_minutes_after_loss: int = 30


class DSLExecutionPreferences(BaseModel):
    order_type: Literal["MARKET", "LIMIT"] = "MARKET"
    execution_mode: Literal["PAPER_TRADING"] = "PAPER_TRADING"


class DSLLifecycle(BaseModel):
    version: int = 1
    status: str = "DRAFT"


class StrategyDSLv2(BaseModel):
    dsl_version: Literal["2.0"] = "2.0"
    metadata: DSLMetadata
    market_scope: DSLMarketScope = Field(default_factory=DSLMarketScope)
    indicators: List[DSLIndicatorSpec] = Field(default_factory=list)
    entry: DSLEntryRules = Field(default_factory=DSLEntryRules)
    exit: DSLExitRules = Field(default_factory=DSLExitRules)
    position_sizing: DSLPositionSizing = Field(default_factory=DSLPositionSizing)
    risk_constraints: DSLRiskConstraints = Field(default_factory=DSLRiskConstraints)
    execution_preferences: DSLExecutionPreferences = Field(default_factory=DSLExecutionPreferences)
    python_code: Optional[str] = None
    unsupported_requests: List[str] = Field(default_factory=list)
    lifecycle: DSLLifecycle = Field(default_factory=DSLLifecycle)


def compile_dsl_to_v1_config(dsl: StrategyDSLv2) -> Dict[str, Any]:
    """Compile validated StrategyDSLv2 into the deterministic rule_engine v1 config dict."""
    ind_params: Dict[str, Any] = {}
    for ind in dsl.indicators:
        t = ind.type.upper()
        if t == "EMA":
            period = int(ind.params.get("period", 20))
            if ind.id in ("ema_fast", "ema_slow", "ema_mid", "ema_trend", "ema_long"):
                ind_params[ind.id] = period
            elif "ema_fast" not in ind_params:
                ind_params["ema_fast"] = period
            elif "ema_slow" not in ind_params:
                ind_params["ema_slow"] = period
            elif "ema_long" not in ind_params:
                ind_params["ema_long"] = period
        elif t == "SMA":
            ind_params["sma_period"] = int(ind.params.get("period", 20))
        elif t == "ATR":
            ind_params["atr_period"] = int(ind.params.get("period", 14))
        elif t == "RSI":
            ind_params["rsi_period"] = int(ind.params.get("period", 14))
        elif t == "BB":
            ind_params["bb_period"] = int(ind.params.get("period", 20))
            ind_params["bb_mult"] = float(ind.params.get("mult", 2.0))
        elif t == "SUPERTREND":
            ind_params["st_period"] = int(ind.params.get("period", 10))
            ind_params["st_mult"] = float(ind.params.get("mult", 3.0))
        elif t in ("SMC", "SR"):
            ind_params["sr_lookback"] = int(ind.params.get("lookback", 20))

    sl_pct = float(dsl.exit.stop_loss.value)
    if dsl.exit.take_profit.type == "RR_MULTIPLE":
        tp_pct = round(sl_pct * float(dsl.exit.take_profit.value), 4)
    else:
        tp_pct = float(dsl.exit.take_profit.value)

    if dsl.exit.stop_loss.type == "ATR":
        ind_params["atr_period"] = int(dsl.exit.stop_loss.atr_period)

    return {
        "timeframe": dsl.market_scope.entry_timeframe,
        "higher_timeframe_filter": dsl.market_scope.higher_timeframe_filter,
        "htf_rules": [r.model_dump() for r in dsl.market_scope.htf_rules] if dsl.market_scope.htf_rules else None,
        "direction": dsl.entry.direction,
        "session": dsl.market_scope.session,
        "indicators": ind_params,
        "buy_logic": dsl.entry.long_logic.upper(),
        "buy_conditions": [c.model_dump() for c in dsl.entry.long_conditions],
        "sell_logic": dsl.entry.short_logic.upper(),
        "sell_conditions": [c.model_dump() for c in dsl.entry.short_conditions],
        "sl_type": dsl.exit.stop_loss.type,
        "sl_pct": sl_pct,
        "atr_period": int(dsl.exit.stop_loss.atr_period),
        "atr_multiplier": float(dsl.exit.stop_loss.atr_multiplier),
        "dynamic_atr": bool(dsl.exit.stop_loss.dynamic_atr),
        "tp_pct": tp_pct,
        "tp_targets": [t.model_dump() for t in dsl.exit.targets] if dsl.exit.targets else None,
        "trailing_stop_pct": dsl.exit.trailing_stop_pct,
        "risk_per_trade_pct": float(dsl.position_sizing.risk_per_trade_pct),
        **({"python_code": dsl.python_code} if dsl.metadata.author_mode == "CODE_LAB" and dsl.python_code else {}),
    }


def upcast_v1_to_dsl(
    name: str,
    config: Dict[str, Any],
    description: str = "",
    version: int = 1,
    status: str = "DRAFT",
    instruments: Optional[List[str]] = None,
    unsupported_requests: Optional[List[str]] = None,
) -> StrategyDSLv2:
    """Upcast a v1 rule_engine config dict into a StrategyDSLv2 specification."""
    ind_dict: Dict[str, Any] = config.get("indicators", {})
    ind_specs: List[DSLIndicatorSpec] = []
    for k, v in ind_dict.items():
        if k.startswith("ema_"):
            ind_specs.append(DSLIndicatorSpec(id=k, type="EMA", params={"period": int(v)}))
        elif k == "rsi_period":
            ind_specs.append(DSLIndicatorSpec(id="rsi", type="RSI", params={"period": int(v)}))
        elif k == "bb_period":
            ind_specs.append(
                DSLIndicatorSpec(
                    id="bb",
                    type="BB",
                    params={"period": int(v), "mult": float(ind_dict.get("bb_mult", 2.0))},
                )
            )
        elif k == "st_period":
            ind_specs.append(
                DSLIndicatorSpec(
                    id="supertrend",
                    type="SUPERTREND",
                    params={"period": int(v), "mult": float(ind_dict.get("st_mult", 3.0))},
                )
            )
        elif k == "sr_lookback":
            ind_specs.append(DSLIndicatorSpec(id="smc", type="SMC", params={"lookback": int(v)}))

    dsl = StrategyDSLv2(
        metadata=DSLMetadata(
            name=name,
            description=description,
            dna_hash=compute_strategy_dna(config),
        ),
        market_scope=DSLMarketScope(
            instruments=instruments or ["BTC-USD"],
            entry_timeframe=str(config.get("timeframe", "15m")),
            higher_timeframe_filter=config.get("higher_timeframe_filter"),
            htf_rules=[DSLHigherTimeframeConfig(**r) for r in config["htf_rules"]] if config.get("htf_rules") else None,
            session=str(config.get("session", "24/7")),
        ),
        indicators=ind_specs,
        entry=DSLEntryRules(
            direction=str(config.get("direction", "BOTH")).upper(),  # type: ignore[arg-type]
            long_logic=str(config.get("buy_logic", "AND")).upper(),
            long_conditions=[
                DSLConditionGroup(**c) if isinstance(c, dict) and "conditions" in c else DSLCondition(**c)
                for c in config.get("buy_conditions", [])
            ],
            short_logic=str(config.get("sell_logic", "AND")).upper(),
            short_conditions=[
                DSLConditionGroup(**c) if isinstance(c, dict) and "conditions" in c else DSLCondition(**c)
                for c in config.get("sell_conditions", [])
            ],
        ),
        exit=DSLExitRules(
            stop_loss=DSLStopLoss(type="PERCENT", value=float(config.get("sl_pct", 1.5))),
            take_profit=DSLTakeProfit(type="PERCENT", value=float(config.get("tp_pct", 3.0))),
            trailing_stop_pct=config.get("trailing_stop_pct"),
        ),
        position_sizing=DSLPositionSizing(
            risk_per_trade_pct=float(config.get("risk_per_trade_pct", 1.0))
        ),
        unsupported_requests=unsupported_requests or [],
        lifecycle=DSLLifecycle(version=version, status=status),
    )
    return dsl
