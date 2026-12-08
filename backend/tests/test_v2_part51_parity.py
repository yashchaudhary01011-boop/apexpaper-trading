"""Part 5.1 Tests: ATR Stop-Loss, Multi-TP Partial Exits, Gap Fills & Execution Parity."""
from typing import List
import pytest

from app.apexpilot.backtester import _simulate_candles_slice
from app.apexpilot.dsl_v2 import StrategyDSLv2, compile_dsl_to_v1_config
from app.apexpilot.rule_engine import compute_sl_tp_prices
from app.apexpilot.validator import validate_strategy_dsl
from app.market_data.base import NormalizedCandle


def test_atr_stop_loss_calculation_and_validation():
    cfg = {"sl_type": "ATR", "atr_period": 14, "atr_multiplier": 2.0, "tp_pct": 4.0}
    sl_buy, tp_buy, _, err = compute_sl_tp_prices(100.0, "BUY", cfg, atr_value=2.5)
    assert err is None
    assert sl_buy == 95.0  # 100 - 2.5*2
    assert tp_buy == 104.0

    sl_sell, tp_sell, _, err2 = compute_sl_tp_prices(100.0, "SELL", cfg, atr_value=2.5)
    assert err2 is None
    assert sl_sell == 105.0  # 100 + 2.5*2
    assert tp_sell == 96.0

    # Missing or zero ATR rejected
    _, _, _, err_missing = compute_sl_tp_prices(100.0, "BUY", cfg, atr_value=None)
    assert err_missing is not None
    _, _, _, err_zero = compute_sl_tp_prices(100.0, "BUY", cfg, atr_value=0.0)
    assert err_zero is not None

    # Validator rejects invalid ATR multiplier
    bad_dsl = StrategyDSLv2.model_validate(
        {
            "dsl_version": "2.0",
            "metadata": {"name": "Bad ATR"},
            "market_scope": {"instruments": ["BTC-USD"], "entry_timeframe": "15m"},
            "entry": {"direction": "LONG", "long_conditions": [{"left": "close", "op": ">", "right": 0}]},
            "exit": {"stop_loss": {"type": "ATR", "atr_period": 14, "atr_multiplier": 25.0}},
        }
    )
    val = validate_strategy_dsl(bad_dsl)
    assert val.is_valid is False
    assert any(e.code == "INVALID_ATR_STOP_LOSS" for e in val.errors)


def test_multi_tp_validation_and_partial_exits_with_conservative_sl():
    # Sum != 100% rejected
    bad_dsl = StrategyDSLv2.model_validate(
        {
            "dsl_version": "2.0",
            "metadata": {"name": "Bad Multi TP"},
            "market_scope": {"instruments": ["BTC-USD"], "entry_timeframe": "15m"},
            "entry": {"direction": "LONG", "long_conditions": [{"left": "close", "op": ">", "right": 0}]},
            "exit": {"targets": [{"tp_pct": 1.0, "close_pct": 40.0}, {"tp_pct": 2.0, "close_pct": 40.0}]},
        }
    )
    val = validate_strategy_dsl(bad_dsl)
    assert val.is_valid is False
    assert any(e.code == "INVALID_MULTI_TP_ALLOCATION" for e in val.errors)

    # Valid 50%/50% Multi-TP + ATR SL in backtester
    good_dsl = StrategyDSLv2.model_validate(
        {
            "dsl_version": "2.0",
            "metadata": {"name": "ATR + Multi TP"},
            "market_scope": {"instruments": ["BTC-USD"], "entry_timeframe": "15m"},
            "entry": {"direction": "LONG", "long_conditions": [{"left": "close", "op": ">", "right": 0}]},
            "exit": {
                "stop_loss": {"type": "ATR", "atr_period": 10, "atr_multiplier": 2.0},
                "targets": [{"tp_pct": 1.0, "close_pct": 50.0}, {"tp_pct": 3.0, "close_pct": 50.0}],
            },
        }
    )
    assert validate_strategy_dsl(good_dsl).is_valid is True
    cfg = compile_dsl_to_v1_config(good_dsl)

    t0 = 1_700_000_000
    candles: List[NormalizedCandle] = []
    for i in range(40):
        c = 100.0 + i * 0.2
        candles.append(NormalizedCandle(symbol="BTC-USD", timeframe="15m", time=t0 + i * 900, open=c - 0.1, high=c + 0.5, low=c - 0.5, close=c, volume=100.0))
    # Bar 40: hits TP1 (+1%) and TP2 (+3%), plus trailing bar 41 so bar 40 exits are evaluated
    candles.append(NormalizedCandle(symbol="BTC-USD", timeframe="15m", time=t0 + 40 * 900, open=108.0, high=115.0, low=107.8, close=114.0, volume=200.0))
    candles.append(NormalizedCandle(symbol="BTC-USD", timeframe="15m", time=t0 + 41 * 900, open=114.0, high=114.5, low=113.5, close=114.0, volume=100.0))
    sim = _simulate_candles_slice(cfg, "BTC-USD", candles, 100000.0, 1.0, 1.0, 0.0, 0.0, 0.0)
    assert len(sim["trades"]) >= 1
    # Reconcile net_pnl with equity curve
    total_trade_pnl = sum(t["net_pnl"] for t in sim["trades"])
    assert sim["net_pnl"] == pytest.approx(total_trade_pnl, abs=0.25)


def test_simultaneous_sl_tp_and_gap_through_stop_conservative_fill():
    t0 = 1_700_000_000
    candles: List[NormalizedCandle] = [
        NormalizedCandle(symbol="BTC-USD", timeframe="15m", time=t0 + i * 900, open=100.0, high=101.0, low=99.0, close=100.0, volume=100.0)
        for i in range(36)
    ]
    # Next bar after entry: gaps down to 90.0 (below 1.5% SL=98.5) AND has high=110.0 (above TP=103.0)
    # Conservative rule: SL checked FIRST, gap-through-stop fills at bar.open (90.0)!
    candles.append(NormalizedCandle(symbol="BTC-USD", timeframe="15m", time=t0 + 36 * 900, open=100.0, high=100.2, low=99.8, close=100.0, volume=100.0))
    candles.append(NormalizedCandle(symbol="BTC-USD", timeframe="15m", time=t0 + 37 * 900, open=90.0, high=110.0, low=89.0, close=95.0, volume=500.0))
    candles.append(NormalizedCandle(symbol="BTC-USD", timeframe="15m", time=t0 + 38 * 900, open=95.0, high=95.5, low=94.5, close=95.0, volume=100.0))
    cfg = {
        "timeframe": "15m",
        "direction": "LONG",
        "buy_logic": "AND",
        "buy_conditions": [{"left": "close", "op": ">", "right": 0}],
        "sell_conditions": [],
        "sl_type": "PERCENT",
        "sl_pct": 1.5,
        "tp_pct": 3.0,
    }
    sim = _simulate_candles_slice(cfg, "BTC-USD", candles, 100000.0, 1.0, 1.0, 0.0, 0.0, 0.0)
    assert len(sim["trades"]) >= 1
    t = sim["trades"][0]
    assert t["close_reason"] == "SL"
    assert t["exit_price"] == pytest.approx(90.0, abs=0.01)
