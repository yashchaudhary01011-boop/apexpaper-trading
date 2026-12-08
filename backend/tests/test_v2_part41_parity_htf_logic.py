"""Part 4.1 Tests: Multi-Timeframe (HTF) No-Lookahead, AND/OR Logic, Nested Groups & Execution Parity."""
from typing import List
import pytest

from app.apexpilot.backtester import _simulate_candles_slice
from app.apexpilot.dsl_v2 import StrategyDSLv2, compile_dsl_to_v1_config
from app.apexpilot.rule_engine import evaluate_strategy_on_candles
from app.apexpilot.validator import validate_strategy_dsl
from app.market_data.base import NormalizedCandle


def _make_trend_candles(
    timeframe: str,
    start_ts: int,
    step_sec: int,
    count: int,
    start_price: float,
    delta_per_bar: float,
) -> List[NormalizedCandle]:
    out: List[NormalizedCandle] = []
    price = start_price
    for i in range(count):
        o = price
        c = price + delta_per_bar
        h = max(o, c) + 0.5
        l = min(o, c) - 0.5
        out.append(
            NormalizedCandle(
                symbol="BTC-USD",
                timeframe=timeframe,
                time=start_ts + i * step_sec,
                open=o,
                high=h,
                low=l,
                close=c,
                volume=100.0,
            )
        )
        price = c
    return out


def _always_buy_config(htf: str | None = None, buy_logic: str = "AND") -> dict:
    return {
        "timeframe": "15m",
        "higher_timeframe_filter": htf,
        "direction": "LONG",
        "indicators": {"ema_fast": 5, "ema_slow": 10, "ema_trend": 20},
        "buy_logic": buy_logic,
        "buy_conditions": [
            {"left": "close", "op": ">", "right": 0, "label": "Price > 0"},
        ],
        "sell_conditions": [],
        "sl_pct": 1.5,
        "tp_pct": 3.0,
    }


def test_htf_15m_with_bullish_1h_and_4h_confirmation():
    t0 = 1_700_000_000
    entry_candles = _make_trend_candles("15m", t0, 900, 40, 100.0, 0.5)
    entry_close = entry_candles[-1].time + 900
    # Completed 1h candles ending before entry_close, strong uptrend
    htf_1h = _make_trend_candles("1h", entry_close - 30 * 3600, 3600, 30, 100.0, 2.0)
    sig, sat, snap, reason = evaluate_strategy_on_candles(_always_buy_config("1h"), entry_candles, htf_candles=htf_1h)
    assert sig == "BUY"
    assert snap["htf_status"] == 1.0
    assert "1h confirmed BUY" in reason

    # 4h trend confirmation
    htf_4h = _make_trend_candles("4h", entry_close - 30 * 14400, 14400, 30, 100.0, 4.0)
    sig4, _, snap4, reason4 = evaluate_strategy_on_candles(_always_buy_config("4h"), entry_candles, htf_candles=htf_4h)
    assert sig4 == "BUY"
    assert snap4["htf_status"] == 1.0
    assert "4h confirmed BUY" in reason4


def test_htf_bearish_rejection_and_incomplete_candle_no_lookahead():
    t0 = 1_700_000_000
    entry_candles = _make_trend_candles("15m", t0, 900, 40, 100.0, 0.5)
    entry_close = entry_candles[-1].time + 900

    # Completed 1h candles are strictly bearish (downtrend)
    htf_bear = _make_trend_candles("1h", entry_close - 30 * 3600, 3600, 30, 200.0, -2.0)
    # Add an INCOMPLETE future/forming 1h candle with a massive bullish spike (must be ignored!)
    forming_bar = NormalizedCandle(
        symbol="BTC-USD",
        timeframe="1h",
        time=entry_close - 1800,  # close_time = entry_close + 1800 > entry_close
        open=100.0,
        high=999.0,
        low=100.0,
        close=999.0,
        volume=500.0,
    )
    sig, _, snap, reason = evaluate_strategy_on_candles(
        _always_buy_config("1h"), entry_candles, htf_candles=htf_bear + [forming_bar]
    )
    assert sig is None
    assert snap["htf_status"] == 0.0
    assert "REJECTED" in reason


def test_htf_missing_or_stale_rejected():
    t0 = 1_700_000_000
    entry_candles = _make_trend_candles("15m", t0, 900, 40, 100.0, 0.5)
    # Missing HTF candles
    sig_missing, _, snap_m, reason_m = evaluate_strategy_on_candles(_always_buy_config("1h"), entry_candles, htf_candles=[])
    assert sig_missing is None
    assert snap_m["htf_status"] == 0.0
    assert "MISSING_OR_STALE_HTF" in reason_m

    # Stale HTF candles (10 hours old)
    stale_htf = _make_trend_candles("1h", entry_candles[-1].time - 40 * 3600, 3600, 25, 100.0, 2.0)
    sig_stale, _, snap_s, reason_s = evaluate_strategy_on_candles(_always_buy_config("1h"), entry_candles, htf_candles=stale_htf)
    assert sig_stale is None
    assert snap_s["htf_status"] == 0.0
    assert "MISSING_OR_STALE_HTF" in reason_s


def test_and_or_and_nested_condition_groups():
    t0 = 1_700_000_000
    candles = _make_trend_candles("15m", t0, 900, 40, 100.0, 0.5)

    # AND: all true -> BUY
    cfg_and_ok = {
        "timeframe": "15m",
        "direction": "LONG",
        "buy_logic": "AND",
        "buy_conditions": [
            {"left": "close", "op": ">", "right": 50},
            {"left": "close", "op": "<", "right": 500},
        ],
        "sell_conditions": [],
    }
    assert evaluate_strategy_on_candles(cfg_and_ok, candles)[0] == "BUY"

    # AND: one false -> None
    cfg_and_fail = {**cfg_and_ok, "buy_conditions": [{"left": "close", "op": ">", "right": 50}, {"left": "close", "op": ">", "right": 9999}]}
    assert evaluate_strategy_on_candles(cfg_and_fail, candles)[0] is None

    # OR: one true -> BUY
    cfg_or_ok = {**cfg_and_fail, "buy_logic": "OR"}
    assert evaluate_strategy_on_candles(cfg_or_ok, candles)[0] == "BUY"

    # OR: all false -> None
    cfg_or_fail = {
        "timeframe": "15m",
        "direction": "LONG",
        "buy_logic": "OR",
        "buy_conditions": [{"left": "close", "op": "<", "right": 0}, {"left": "close", "op": ">", "right": 9999}],
        "sell_conditions": [],
    }
    assert evaluate_strategy_on_candles(cfg_or_fail, candles)[0] is None

    # Mixed nested group: (False AND True) OR (True AND True) -> BUY
    cfg_nested = {
        "timeframe": "15m",
        "direction": "LONG",
        "buy_logic": "OR",
        "buy_conditions": [
            {"logic": "AND", "conditions": [{"left": "close", "op": "<", "right": 0}, {"left": "close", "op": ">", "right": 50}]},
            {"logic": "AND", "conditions": [{"left": "close", "op": ">", "right": 50}, {"left": "close", "op": "<", "right": 500}]},
        ],
        "sell_conditions": [],
    }
    assert evaluate_strategy_on_candles(cfg_nested, candles)[0] == "BUY"


def test_invalid_logic_operator_rejected_by_validator_and_parity_with_backtester():
    dsl = StrategyDSLv2.model_validate(
        {
            "dsl_version": "2.0",
            "metadata": {"name": "Bad Logic"},
            "market_scope": {"instruments": ["BTC-USD"], "entry_timeframe": "15m"},
            "entry": {
                "direction": "LONG",
                "long_logic": "XOR",
                "long_conditions": [{"left": "close", "op": ">", "right": 10}],
            },
        }
    )
    val = validate_strategy_dsl(dsl)
    assert val.is_valid is False
    assert any(e.code == "INVALID_LOGIC_OPERATOR" for e in val.errors)

    # Parity: compiled DSL with OR + HTF produces identical blocked/allowed behavior in backtester
    valid_dsl = StrategyDSLv2.model_validate(
        {
            "dsl_version": "2.0",
            "metadata": {"name": "OR + 1H Parity"},
            "market_scope": {"instruments": ["BTC-USD"], "entry_timeframe": "15m", "higher_timeframe_filter": "1h"},
            "entry": {
                "direction": "LONG",
                "long_logic": "OR",
                "long_conditions": [
                    {"left": "close", "op": "<", "right": 0},
                    {"left": "close", "op": ">", "right": 10},
                ],
            },
        }
    )
    cfg = compile_dsl_to_v1_config(valid_dsl)
    t0 = 1_700_000_000
    entry_candles = _make_trend_candles("15m", t0, 900, 60, 100.0, 0.5)
    # Bearish 1h HTF -> backtester must execute 0 trades
    bear_htf = _make_trend_candles("1h", t0 - 20 * 3600, 3600, 50, 500.0, -3.0)
    sim_blocked = _simulate_candles_slice(cfg, "BTC-USD", entry_candles, 100000.0, 1.0, 1.0, 2.0, 5.0, 1.5, htf_candles=bear_htf)
    assert len(sim_blocked["trades"]) == 0

    # Bullish 1h HTF -> backtester executes trades
    bull_htf = _make_trend_candles("1h", t0 - 20 * 3600, 3600, 50, 100.0, 3.0)
    sim_allowed = _simulate_candles_slice(cfg, "BTC-USD", entry_candles, 100000.0, 1.0, 1.0, 2.0, 5.0, 1.5, htf_candles=bull_htf)
    assert len(sim_allowed["trades"]) >= 1
