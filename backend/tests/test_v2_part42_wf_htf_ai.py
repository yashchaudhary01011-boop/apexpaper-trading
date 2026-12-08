"""Part 4.2 Tests: Walk-Forward HTF Causal Slicing, AI AND/OR/HTF Parsing & Custom HTF Rules."""
from typing import List
import pytest

from app.apexpilot.architect_service import generate_strategy_architecture
from app.apexpilot.backtester import _slice_htf_for_window, _simulate_candles_slice
from app.apexpilot.dsl_v2 import StrategyDSLv2, compile_dsl_to_v1_config
from app.apexpilot.rule_engine import evaluate_strategy_on_candles
from app.apexpilot.validator import validate_strategy_dsl
from app.market_data.base import NormalizedCandle


def _make_candles(tf: str, start_ts: int, step_sec: int, count: int, start_px: float, delta: float) -> List[NormalizedCandle]:
    out: List[NormalizedCandle] = []
    px = start_px
    for i in range(count):
        o = px
        c = px + delta
        out.append(
            NormalizedCandle(
                symbol="BTC-USD",
                timeframe=tf,
                time=start_ts + i * step_sec,
                open=o,
                high=max(o, c) + 0.5,
                low=min(o, c) - 0.5,
                close=c,
                volume=100.0,
            )
        )
        px = c
    return out


def test_walk_forward_htf_causal_slicing_no_future_leakage():
    t0 = 1_700_000_000
    entry_fold_1 = _make_candles("15m", t0, 900, 40, 100.0, 0.5)
    fold1_close = entry_fold_1[-1].time + 900

    # Past bearish 1h bars inside fold 1 + future bullish 1h bars after fold 1
    past_1h = _make_candles("1h", fold1_close - 25 * 3600, 3600, 25, 200.0, -2.0)
    future_1h = _make_candles("1h", fold1_close, 3600, 10, 200.0, 10.0)
    all_1h = past_1h + future_1h

    sliced = _slice_htf_for_window(all_1h, entry_fold_1, "15m", "1h")
    assert sliced is not None
    assert all((c.time + 3600) <= fold1_close for c in sliced)
    assert len(sliced) == 25

    # Dict slicing for multi-HTF
    sliced_dict = _slice_htf_for_window({"1h": all_1h, "4h": future_1h}, entry_fold_1, "15m")
    assert len(sliced_dict["1h"]) == 25
    assert len(sliced_dict["4h"]) == 0


def test_oos_fold_htf_blocks_bearish_even_when_future_is_bullish():
    t0 = 1_700_000_000
    entry_fold = _make_candles("15m", t0, 900, 50, 100.0, 0.5)
    fold_close = entry_fold[-1].time + 900
    bear_1h = _make_candles("1h", fold_close - 25 * 3600, 3600, 25, 300.0, -3.0)
    future_bull_1h = _make_candles("1h", fold_close, 3600, 10, 300.0, 20.0)

    cfg = {
        "timeframe": "15m",
        "higher_timeframe_filter": "1h",
        "direction": "LONG",
        "indicators": {"ema_fast": 5, "ema_slow": 10, "ema_trend": 20},
        "buy_logic": "AND",
        "buy_conditions": [{"left": "close", "op": ">", "right": 0}],
        "sell_conditions": [],
        "sl_pct": 1.5,
        "tp_pct": 3.0,
    }
    oos_htf = _slice_htf_for_window(bear_1h + future_bull_1h, entry_fold, "15m", "1h")
    sim = _simulate_candles_slice(cfg, "BTC-USD", entry_fold, 100000.0, 1.0, 1.0, 2.0, 5.0, 1.5, htf_candles=oos_htf)
    assert len(sim["trades"]) == 0


@pytest.mark.asyncio
async def test_ai_prompt_and_or_htf_and_needs_input():
    # 1. AND
    r1 = await generate_strategy_architecture("Buy when EMA 20 crosses above EMA 50 AND RSI is above 55, SL 1.5%, TP 3%")
    assert r1["dsl"]["entry"]["long_logic"] == "AND"
    assert r1["compiled_config"]["indicators"]["ema_fast"] == 20
    assert r1["compiled_config"]["indicators"]["ema_slow"] == 50

    # 2. OR
    r2 = await generate_strategy_architecture("Buy when RSI is below 30 OR MACD turns bullish, 15m, SL 1.5%, TP 3%")
    assert r2["dsl"]["entry"]["long_logic"] == "OR"
    assert any(c["op"] == "<" and c["left"] == "rsi" and c["right"] == 30 for c in r2["dsl"]["entry"]["long_conditions"])
    assert any(c["left"] == "macd" and c["op"] == "crosses_above" for c in r2["dsl"]["entry"]["long_conditions"])

    # 3. 15m + 1h & 4h HTF (missing entry condition -> NEEDS_INPUT)
    r3 = await generate_strategy_architecture("Trade on 15 minute chart only when 1 hour and 4 hour trends are bullish.")
    assert r3["dsl"]["market_scope"]["entry_timeframe"] == "15m"
    htf_tfs = [h["timeframe"] for h in (r3["dsl"]["market_scope"]["htf_rules"] or [])]
    assert "1h" in htf_tfs and "4h" in htf_tfs
    assert r3["status"] == "NEEDS_INPUT"

    # 4. Short + support break + RSI < 45
    r4 = await generate_strategy_architecture("Take a short when price breaks support AND RSI is below 45, 15m, SL 1.5%, TP 3%")
    assert r4["dsl"]["entry"]["direction"] == "SHORT"
    assert r4["dsl"]["entry"]["short_logic"] == "AND"
    assert any(c["left"] == "close" and c["right"] == "support" for c in r4["dsl"]["entry"]["short_conditions"])
    assert any(c["left"] == "rsi" and c["right"] == 45 for c in r4["dsl"]["entry"]["short_conditions"])

    # 5. Ambiguous prompt
    r5 = await generate_strategy_architecture("Make me a profitable strategy")
    assert r5["status"] == "NEEDS_INPUT"


def test_custom_multi_htf_rules_validation_and_evaluation():
    dsl = StrategyDSLv2.model_validate(
        {
            "dsl_version": "2.0",
            "metadata": {"name": "Custom Multi HTF"},
            "market_scope": {
                "instruments": ["BTC-USD"],
                "entry_timeframe": "15m",
                "htf_rules": [
                    {"timeframe": "1h", "logic": "AND", "long_conditions": [{"left": "close", "op": ">", "right": "ema_trend"}]},
                    {"timeframe": "4h", "logic": "OR", "long_conditions": [{"left": "rsi", "op": ">", "right": 50}, {"left": "close", "op": ">", "right": "ema_fast"}]},
                ],
            },
            "entry": {"direction": "LONG", "long_conditions": [{"left": "close", "op": ">", "right": 0}]},
        }
    )
    val = validate_strategy_dsl(dsl)
    assert val.is_valid is True

    cfg = compile_dsl_to_v1_config(dsl)
    t0 = 1_700_000_000
    entry_c = _make_candles("15m", t0, 900, 40, 100.0, 0.5)
    end_ts = entry_c[-1].time + 900
    htf_map = {
        "1h": _make_candles("1h", end_ts - 60 * 3600, 3600, 60, 100.0, 2.0),
        "4h": _make_candles("4h", end_ts - 30 * 14400, 14400, 30, 100.0, 3.0),
    }
    sig, _, snap, _ = evaluate_strategy_on_candles(cfg, entry_c, htf_candles=htf_map)
    assert sig == "BUY"
    assert snap["htf_status"] == 1.0
