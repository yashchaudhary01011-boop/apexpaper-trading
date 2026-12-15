"""Deterministic Strategy DSL v2.0 Validation Engine.

Validates schema, market/instrument compatibility, timeframes, indicator operands,
risk limits, and unsupported features. AI cannot override these checks.
"""
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel

from app.apexpilot.dsl_v2 import (
    DSLCondition,
    DSLConditionGroup,
    StrategyDSLv2,
    VALID_OPERATORS,
    VALID_TIMEFRAMES,
)
from app.apexpilot.rule_engine import TF_SECONDS
from app.market_data.manager import market_data_manager

# Exact snapshot keys produced deterministically by indicators.compute_indicator_snapshot
SUPPORTED_SNAPSHOT_KEYS = {
    "close",
    "prev_close",
    "open",
    "high",
    "low",
    "volume",
    "prev_volume",
    "sma",
    "prev_sma",
    "ema_fast",
    "prev_ema_fast",
    "ema_slow",
    "prev_ema_slow",
    "ema_mid",
    "prev_ema_mid",
    "ema_trend",
    "prev_ema_trend",
    "ema_long",
    "rsi",
    "prev_rsi",
    "macd",
    "prev_macd",
    "macd_signal",
    "prev_macd_signal",
    "bb_upper",
    "bb_mid",
    "bb_lower",
    "vwap",
    "prev_vwap",
    "atr",
    "supertrend",
    "st_dir",
    "prev_st_dir",
    "resistance",
    "support",
    "pdh",
    "pdl",
    "bull_sweep",
    "bear_sweep",
    "bos_bull",
    "bos_bear",
    "fvg_bull",
    "fvg_bear",
    "ob_bull",
    "ob_bear",
}

UNSUPPORTED_CONCEPT_KEYWORDS = {
    "ichimoku": "Ichimoku Cloud is not implemented in indicators.py.",
    "elliott": "Elliott Wave counting is not supported by the deterministic engine.",
    "harmonic": "Harmonic patterns (Gartley/Bat/Butterfly) are not supported.",
    "footprint": "Orderflow footprint / volume delta requires tick-level L2 data not available in OHLCV feeds.",
    "orderflow": "Orderflow imbalance requires L2 order book data.",
    "options chain": "Options Greeks / chain data are not supported in this simulator.",
    "delta neutral": "Options delta-neutral hedging is not supported.",
}


class ValidationIssue(BaseModel):
    field: str
    code: str
    explanation: str
    suggested_correction: str


class ValidationResult(BaseModel):
    status: Literal["VALID", "INVALID", "NEEDS_INPUT", "UNSUPPORTED_FEATURE"]
    is_valid: bool
    errors: List[ValidationIssue] = []
    warnings: List[ValidationIssue] = []


def detect_unsupported_concepts(prompt_text: str) -> List[str]:
    low = (prompt_text or "").lower()
    found: List[str] = []
    for kw, reason in UNSUPPORTED_CONCEPT_KEYWORDS.items():
        if kw in low:
            found.append(f"{kw}: {reason}")
    return found


def validate_strategy_dsl(
    dsl: StrategyDSLv2,
    missing_fields: Optional[List[str]] = None,
) -> ValidationResult:
    errors: List[ValidationIssue] = []
    warnings: List[ValidationIssue] = []

    # 1. Execution mode lock
    if dsl.execution_preferences.execution_mode != "PAPER_TRADING":
        errors.append(
            ValidationIssue(
                field="execution_preferences.execution_mode",
                code="LIVE_TRADING_FORBIDDEN",
                explanation="ApexPaper only permits PAPER_TRADING execution.",
                suggested_correction="Set execution_mode to 'PAPER_TRADING'.",
            )
        )

    # 2. Unsupported requested concepts
    if dsl.unsupported_requests:
        for req in dsl.unsupported_requests:
            errors.append(
                ValidationIssue(
                    field="unsupported_requests",
                    code="UNSUPPORTED_FEATURE",
                    explanation=f"Requested feature cannot be evaluated deterministically: {req}",
                    suggested_correction="Remove unsupported concept or replace with supported EMA/RSI/MACD/Bollinger/Supertrend/VWAP/SMC rules.",
                )
            )

    # 3. Timeframe validity
    if dsl.market_scope.entry_timeframe not in VALID_TIMEFRAMES:
        errors.append(
            ValidationIssue(
                field="market_scope.entry_timeframe",
                code="INVALID_TIMEFRAME",
                explanation=f"Timeframe '{dsl.market_scope.entry_timeframe}' is not supported.",
                suggested_correction=f"Use one of: {', '.join(VALID_TIMEFRAMES)}.",
            )
        )

    if dsl.market_scope.higher_timeframe_filter:
        htf = dsl.market_scope.higher_timeframe_filter
        if htf not in VALID_TIMEFRAMES:
            errors.append(
                ValidationIssue(
                    field="market_scope.higher_timeframe_filter",
                    code="INVALID_HTF_TIMEFRAME",
                    explanation=f"Higher timeframe '{htf}' is not supported.",
                    suggested_correction=f"Use one of: {', '.join(VALID_TIMEFRAMES)}.",
                )
            )
        elif TF_SECONDS.get(htf, 0) <= TF_SECONDS.get(dsl.market_scope.entry_timeframe, 0):
            errors.append(
                ValidationIssue(
                    field="market_scope.higher_timeframe_filter",
                    code="HTF_MUST_EXCEED_ENTRY_TIMEFRAME",
                    explanation=f"Higher timeframe '{htf}' must be strictly larger than entry timeframe '{dsl.market_scope.entry_timeframe}'.",
                    suggested_correction="Choose a higher timeframe such as 1h or 4h for a 15m entry.",
                )
            )

    if dsl.market_scope.htf_rules:
        for idx, hrule in enumerate(dsl.market_scope.htf_rules):
            if hrule.timeframe not in VALID_TIMEFRAMES:
                errors.append(
                    ValidationIssue(
                        field=f"market_scope.htf_rules[{idx}].timeframe",
                        code="INVALID_HTF_TIMEFRAME",
                        explanation=f"HTF rule timeframe '{hrule.timeframe}' is not supported.",
                        suggested_correction=f"Use one of: {', '.join(VALID_TIMEFRAMES)}.",
                    )
                )
            elif TF_SECONDS.get(hrule.timeframe, 0) <= TF_SECONDS.get(dsl.market_scope.entry_timeframe, 0):
                errors.append(
                    ValidationIssue(
                        field=f"market_scope.htf_rules[{idx}].timeframe",
                        code="HTF_MUST_EXCEED_ENTRY_TIMEFRAME",
                        explanation=f"HTF rule '{hrule.timeframe}' must exceed entry timeframe '{dsl.market_scope.entry_timeframe}'.",
                        suggested_correction="Choose 1h, 4h, or 1d for intraday entry timeframes.",
                    )
                )
            if (hrule.logic or "").upper() not in ("AND", "OR"):
                errors.append(
                    ValidationIssue(
                        field=f"market_scope.htf_rules[{idx}].logic",
                        code="INVALID_LOGIC_OPERATOR",
                        explanation=f"HTF logic '{hrule.logic}' is not supported.",
                        suggested_correction="Use 'AND' or 'OR'.",
                    )
                )

    # 4. Instrument registry compatibility
    if not dsl.market_scope.instruments:
        errors.append(
            ValidationIssue(
                field="market_scope.instruments",
                code="MISSING_INSTRUMENT",
                explanation="At least one instrument symbol must be selected.",
                suggested_correction="Select a valid symbol such as BTC-USD, NIFTY50, or GOLD-MCX.",
            )
        )
    else:
        for sym in dsl.market_scope.instruments:
            if not market_data_manager.get_instrument(sym):
                errors.append(
                    ValidationIssue(
                        field="market_scope.instruments",
                        code="UNKNOWN_INSTRUMENT",
                        explanation=f"Instrument '{sym}' is not in the 36-instrument ApexPaper registry.",
                        suggested_correction="Choose a supported symbol from /api/market/instruments.",
                    )
                )

    # 5. Entry conditions, AND/OR logic, nested groups & operand compatibility
    for side_label, logic_val in (("long_logic", dsl.entry.long_logic), ("short_logic", dsl.entry.short_logic)):
        if (logic_val or "").upper() not in ("AND", "OR"):
            errors.append(
                ValidationIssue(
                    field=f"entry.{side_label}",
                    code="INVALID_LOGIC_OPERATOR",
                    explanation=f"Logic operator '{logic_val}' is not supported.",
                    suggested_correction="Use 'AND' or 'OR'.",
                )
            )

    def _flatten_conditions(items: List[Any], path_prefix: str) -> List[DSLCondition]:
        flat: List[DSLCondition] = []
        for idx, item in enumerate(items):
            if isinstance(item, DSLConditionGroup):
                if item.logic.upper() not in ("AND", "OR"):
                    errors.append(
                        ValidationIssue(
                            field=f"{path_prefix}[{idx}].logic",
                            code="INVALID_LOGIC_OPERATOR",
                            explanation=f"Nested group logic '{item.logic}' is not supported.",
                            suggested_correction="Use 'AND' or 'OR'.",
                        )
                    )
                flat.extend(_flatten_conditions(item.conditions, f"{path_prefix}[{idx}].conditions"))
            else:
                flat.append(item)
        return flat

    all_conds = _flatten_conditions(dsl.entry.long_conditions, "entry.long_conditions") + _flatten_conditions(
        dsl.entry.short_conditions, "entry.short_conditions"
    )
    if dsl.market_scope.htf_rules:
        for idx, hrule in enumerate(dsl.market_scope.htf_rules):
            all_conds.extend(_flatten_conditions(hrule.long_conditions, f"market_scope.htf_rules[{idx}].long_conditions"))
            all_conds.extend(_flatten_conditions(hrule.short_conditions, f"market_scope.htf_rules[{idx}].short_conditions"))
    if dsl.metadata.author_mode == "CODE_LAB" or dsl.python_code:
        from app.apexpilot.code_sandbox import validate_python_strategy_ast
        py_res = validate_python_strategy_ast(dsl.python_code or "")
        for perr in py_res.get("errors", []):
            errors.append(
                ValidationIssue(
                    field="python_code",
                    code=perr.get("code", "PYTHON_SANDBOX_ERROR"),
                    explanation=f"Line {perr.get('line', 1)}: {perr.get('message', 'Invalid Python code')}",
                    suggested_correction="Fix the Python syntax or sandbox restriction and define generate_signal(ctx).",
                )
            )
    elif not all_conds:
        errors.append(
            ValidationIssue(
                field="entry",
                code="MISSING_CONDITIONS",
                explanation="Strategy must define at least one LONG or SHORT entry condition.",
                suggested_correction="Add at least one supported indicator or price condition.",
            )
        )
    for idx, cond in enumerate(all_conds):
        if cond.op not in VALID_OPERATORS:
            errors.append(
                ValidationIssue(
                    field=f"entry.conditions[{idx}].op",
                    code="INVALID_OPERATOR",
                    explanation=f"Operator '{cond.op}' is not supported.",
                    suggested_correction=f"Use one of: {', '.join(VALID_OPERATORS)}.",
                )
            )
        for side_name, operand in (("left", cond.left), ("right", cond.right)):
            if isinstance(operand, str) and operand not in SUPPORTED_SNAPSHOT_KEYS:
                errors.append(
                    ValidationIssue(
                        field=f"entry.conditions[{idx}].{side_name}",
                        code="UNKNOWN_OPERAND",
                        explanation=f"Operand '{operand}' is not computed by compute_indicator_snapshot.",
                        suggested_correction="Use a supported indicator key such as ema_fast, ema_slow, rsi, close, vwap, bull_sweep, bos_bull.",
                    )
                )

    # 6. Risk & Exit parameter bounds
    if dsl.exit.stop_loss.type == "ATR":
        if dsl.exit.stop_loss.atr_period < 2 or dsl.exit.stop_loss.atr_period > 100:
            errors.append(
                ValidationIssue(
                    field="exit.stop_loss.atr_period",
                    code="INVALID_ATR_STOP_LOSS",
                    explanation=f"ATR period {dsl.exit.stop_loss.atr_period} must be between 2 and 100.",
                    suggested_correction="Set atr_period to 14.",
                )
            )
        if dsl.exit.stop_loss.atr_multiplier <= 0.1 or dsl.exit.stop_loss.atr_multiplier > 10.0:
            errors.append(
                ValidationIssue(
                    field="exit.stop_loss.atr_multiplier",
                    code="INVALID_ATR_STOP_LOSS",
                    explanation=f"ATR multiplier {dsl.exit.stop_loss.atr_multiplier} must be in (0.1, 10.0].",
                    suggested_correction="Set atr_multiplier between 1.0 and 3.0.",
                )
            )
    else:
        sl_val = dsl.exit.stop_loss.value
        if sl_val <= 0 or sl_val > 25.0:
            errors.append(
                ValidationIssue(
                    field="exit.stop_loss.value",
                    code="INVALID_STOP_LOSS",
                    explanation=f"Stop-loss value {sl_val} must be > 0 and <= 25%.",
                    suggested_correction="Set stop_loss.value between 0.2 and 10.0.",
                )
            )

    if dsl.exit.targets:
        if len(dsl.exit.targets) > 5:
            errors.append(
                ValidationIssue(
                    field="exit.targets",
                    code="INVALID_MULTI_TP_ALLOCATION",
                    explanation="At most 5 take-profit targets are supported.",
                    suggested_correction="Configure 1 to 5 targets.",
                )
            )
        total_alloc = sum(t.close_pct for t in dsl.exit.targets)
        if abs(total_alloc - 100.0) > 1e-4:
            errors.append(
                ValidationIssue(
                    field="exit.targets",
                    code="INVALID_MULTI_TP_ALLOCATION",
                    explanation=f"Multi-TP exit allocations sum to {total_alloc}%, must equal 100%.",
                    suggested_correction="Adjust target close_pct values so they sum to 100.",
                )
            )
        prev_tp = 0.0
        for idx, t in enumerate(dsl.exit.targets):
            if t.tp_pct <= prev_tp or t.close_pct <= 0:
                errors.append(
                    ValidationIssue(
                        field=f"exit.targets[{idx}]",
                        code="INVALID_MULTI_TP_TARGET",
                        explanation="Each TP target must have strictly increasing tp_pct > 0 and close_pct > 0.",
                        suggested_correction="Ensure tp1 < tp2 < tp3 and positive close percentages.",
                    )
                )
            prev_tp = t.tp_pct
    tp_val = dsl.exit.take_profit.value
    if tp_val <= 0 or tp_val > 100.0:
        errors.append(
            ValidationIssue(
                field="exit.take_profit.value",
                code="INVALID_TAKE_PROFIT",
                explanation=f"Take-profit value {tp_val} must be > 0 and <= 100.",
                suggested_correction="Set take_profit.value > 0.",
            )
        )
    risk_pct = dsl.position_sizing.risk_per_trade_pct
    if risk_pct < 0.1 or risk_pct > 10.0:
        errors.append(
            ValidationIssue(
                field="position_sizing.risk_per_trade_pct",
                code="RISK_LIMIT_EXCEEDED",
                explanation=f"Risk per trade {risk_pct}% is outside allowed paper-trading bounds (0.1% - 10.0%).",
                suggested_correction="Set risk_per_trade_pct between 0.25 and 5.0.",
            )
        )

    # Determine status
    if any(e.code == "UNSUPPORTED_FEATURE" for e in errors):
        status: Literal["VALID", "INVALID", "NEEDS_INPUT", "UNSUPPORTED_FEATURE"] = "UNSUPPORTED_FEATURE"
    elif errors:
        status = "INVALID"
    elif missing_fields:
        status = "NEEDS_INPUT"
    else:
        status = "VALID"

    return ValidationResult(
        status=status,
        is_valid=(status == "VALID"),
        errors=errors,
        warnings=warnings,
    )
