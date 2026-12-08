"""ApexPilot AI Strategy Parser, Validator & Explainer (English + Hinglish).

Converts natural language strategy descriptions into validated, safe JSON rule
configurations without executing arbitrary code.
"""
import re
from typing import Any, Dict, List, Optional, Tuple
from app.apexpilot.rule_engine import compute_strategy_dna


def parse_strategy_prompt(
    prompt: str,
    strategy_name: Optional[str] = None,
    timeframe_override: Optional[str] = None,
    sl_pct_override: Optional[float] = None,
    tp_pct_override: Optional[float] = None,
    risk_pct_override: Optional[float] = None,
) -> Dict[str, Any]:
    text = (prompt or "").strip()
    low = text.lower()

    missing_fields: List[str] = []
    questions: List[str] = []

    # 1. Detect Timeframe
    tf_match = re.search(r"\b(1m|5m|15m|1h|4h|1d)\b", low)
    timeframe = timeframe_override or (tf_match.group(1) if tf_match else "15m")
    if not tf_match and not timeframe_override:
        missing_fields.append("timeframe")
        questions.append("Which timeframe should the bot trade on (e.g., 5m, 15m, 1h)? Defaulting to 15m.")

    # 2. Detect SL / TP / Trailing Stop
    sl_match = re.search(r"(?:sl|stop\s*loss|stoploss)\s*[:=]?\s*(\d+(?:\.\d+)?)\s*%?", low)
    tp_match = re.search(r"(?:tp|target|take\s*profit|takeprofit)\s*[:=]?\s*(\d+(?:\.\d+)?)\s*%?", low)
    trail_match = re.search(r"(?:trail|trailing)\s*[:=]?\s*(\d+(?:\.\d+)?)\s*%?", low)
    risk_match = re.search(r"risk\s*[:=]?\s*(\d+(?:\.\d+)?)\s*%?", low)

    sl_pct = sl_pct_override if sl_pct_override is not None else (float(sl_match.group(1)) if sl_match else 1.5)
    tp_pct = tp_pct_override if tp_pct_override is not None else (float(tp_match.group(1)) if tp_match else 3.0)
    trailing_pct = float(trail_match.group(1)) if trail_match else None
    risk_pct = risk_pct_override if risk_pct_override is not None else (float(risk_match.group(1)) if risk_match else 1.0)

    if not sl_match and sl_pct_override is None:
        missing_fields.append("stop_loss")
        questions.append("Stop-Loss % was not specified; using safe default 1.5% SL. Would you like to adjust it?")
    if not tp_match and tp_pct_override is None:
        missing_fields.append("take_profit")
        questions.append("Take-Profit % was not specified; using default 3.0% TP (2:1 R:R).")

    # 3. Detect Trading Session
    session = "24/7"
    if any(k in low for k in ("nse", "bse", "indian", "nifty", "banknifty", "mcx")):
        session = "IST Market Hours"
    elif "london" in low or "ny" in low or "new york" in low:
        session = "London/NY Session"

    # 4. Detect Direction
    direction = "BOTH"
    if ("only buy" in low or "sirf buy" in low or "only long" in low or "take a long" in low) and "sell" not in low and "short" not in low:
        direction = "LONG"
    elif ("only sell" in low or "sirf sell" in low or "only short" in low or "take a short" in low) and "buy" not in low and "long" not in low:
        direction = "SHORT"

    # 5. Detect Indicators & Build Conditions
    indicators: Dict[str, Any] = {}
    buy_conditions: List[Dict[str, Any]] = []
    sell_conditions: List[Dict[str, Any]] = []

    # EMA detection (e.g. ema 9 21, ema 20 50)
    ema_nums = [int(x) for x in re.findall(r"ema\s*[-_/]?\s*(\d+)", low)]
    if "ema" in low or len(ema_nums) >= 2:
        fast = ema_nums[0] if len(ema_nums) >= 1 else 9
        slow = ema_nums[1] if len(ema_nums) >= 2 else 21
        if fast > slow:
            fast, slow = slow, fast
        indicators["ema_fast"] = fast
        indicators["ema_slow"] = slow
        buy_conditions.append(
            {"left": "ema_fast", "op": "crosses_above", "right": "ema_slow", "label": f"EMA {fast} crosses above EMA {slow}"}
        )
        sell_conditions.append(
            {"left": "ema_fast", "op": "crosses_below", "right": "ema_slow", "label": f"EMA {fast} crosses below EMA {slow}"}
        )
        if 200 in ema_nums or "200" in low:
            indicators["ema_long"] = 200
            buy_conditions.append({"left": "close", "op": ">", "right": "ema_long", "label": "Price above EMA 200"})
            sell_conditions.append({"left": "close", "op": "<", "right": "ema_long", "label": "Price below EMA 200"})

    # RSI detection
    if "rsi" in low:
        indicators["rsi_period"] = 14
        rsi_gt = re.search(r"rsi\s*(?:is\s*)?(?:>|above|upar|se upar|se zyada)\s*(\d+)", low)
        rsi_lt = re.search(r"rsi\s*(?:is\s*)?(?:<|below|neeche|se neeche|se kam)\s*(\d+)", low)
        if rsi_gt:
            thresh = int(rsi_gt.group(1))
            buy_conditions.append({"left": "rsi", "op": ">", "right": thresh, "label": f"RSI > {thresh}"})
            sell_conditions.append({"left": "rsi", "op": "<", "right": 100 - thresh, "label": f"RSI < {100 - thresh}"})
        elif rsi_lt:
            thresh = int(rsi_lt.group(1))
            if "recover" in low or "cross" in low:
                buy_conditions.append({"left": "rsi", "op": "crosses_above", "right": thresh, "label": f"RSI recovers above {thresh}"})
                sell_conditions.append({"left": "rsi", "op": "crosses_below", "right": 100 - thresh, "label": f"RSI drops below {100 - thresh}"})
            else:
                buy_conditions.append({"left": "rsi", "op": "<", "right": thresh, "label": f"RSI < {thresh}"})
                sell_conditions.append({"left": "rsi", "op": "<", "right": thresh, "label": f"RSI < {thresh}"})
        else:
            buy_conditions.append({"left": "rsi", "op": ">", "right": 50, "label": "RSI > 50 momentum"})
            sell_conditions.append({"left": "rsi", "op": "<", "right": 50, "label": "RSI < 50 momentum"})

    # VWAP
    if "vwap" in low:
        if any(w in low for w in ("cross", "reclaim", "upar", "above")):
            buy_conditions.append({"left": "close", "op": ">", "right": "vwap", "label": "Price above VWAP"})
            sell_conditions.append({"left": "close", "op": "<", "right": "vwap", "label": "Price below VWAP"})

    # MACD
    if "macd" in low:
        buy_conditions.append({"left": "macd", "op": "crosses_above", "right": "macd_signal", "label": "MACD crosses above Signal"})
        sell_conditions.append({"left": "macd", "op": "crosses_below", "right": "macd_signal", "label": "MACD crosses below Signal"})

    # Supertrend
    if "supertrend" in low:
        indicators["st_period"] = 10
        indicators["st_mult"] = 3.0
        buy_conditions.append({"left": "st_dir", "op": "==", "right": 1, "label": "Supertrend Bullish"})
        sell_conditions.append({"left": "st_dir", "op": "==", "right": -1, "label": "Supertrend Bearish"})

    # Bollinger
    if "bollinger" in low or "bb" in low:
        indicators["bb_period"] = 20
        indicators["bb_mult"] = 2.0
        buy_conditions.append({"left": "close", "op": "<", "right": "bb_lower", "label": "Price at Lower Bollinger Band"})
        sell_conditions.append({"left": "close", "op": ">", "right": "bb_upper", "label": "Price at Upper Bollinger Band"})

    # SMC / Breakout keywords
    if "liquidity" in low or "sweep" in low:
        indicators["sr_lookback"] = 20
        buy_conditions.append({"left": "bull_sweep", "op": "==", "right": 1, "label": "Bullish Liquidity Sweep"})
        sell_conditions.append({"left": "bear_sweep", "op": "==", "right": 1, "label": "Bearish Liquidity Sweep"})
    if "bos" in low or "choch" in low:
        indicators["sr_lookback"] = 15
        buy_conditions.append({"left": "bos_bull", "op": "==", "right": 1, "label": "Bullish BOS/CHOCH"})
        sell_conditions.append({"left": "bos_bear", "op": "==", "right": 1, "label": "Bearish BOS/CHOCH"})
    if "fvg" in low or "fair value" in low:
        buy_conditions.append({"left": "fvg_bull", "op": "==", "right": 1, "label": "Bullish Fair Value Gap"})
        sell_conditions.append({"left": "fvg_bear", "op": "==", "right": 1, "label": "Bearish Fair Value Gap"})
    if "order block" in low or "orderblock" in low:
        buy_conditions.append({"left": "ob_bull", "op": "==", "right": 1, "label": "Bullish Order Block"})
        sell_conditions.append({"left": "ob_bear", "op": "==", "right": 1, "label": "Bearish Order Block"})
    if "breakout" in low or "support" in low or "resistance" in low:
        indicators["sr_lookback"] = 20
        buy_conditions.append({"left": "close", "op": ">", "right": "resistance", "label": "Breakout above Resistance"})
        sell_conditions.append({"left": "close", "op": "<", "right": "support", "label": "Breakdown below Support"})

    # Detect logical operator (OR vs AND)
    has_or = bool(re.search(r"\bor\b", low))
    has_and = bool(re.search(r"\band\b", low))
    entry_logic = "OR" if (has_or and not has_and) else "AND"

    # Fallback if prompt was vague
    is_valid = len(buy_conditions) > 0 or len(sell_conditions) > 0
    if not is_valid:
        missing_fields.append("entry_conditions")
        questions.append(
            "Could not detect specific indicator/price conditions. Please mention at least one indicator or pattern (e.g., EMA 9/21 crossover, RSI < 30, VWAP, Supertrend, Liquidity Sweep, Breakout)."
        )
        # Provide safe default template so UI can still inspect
        indicators = {"ema_fast": 9, "ema_slow": 21}
        buy_conditions = [{"left": "ema_fast", "op": "crosses_above", "right": "ema_slow", "label": "EMA 9 crosses above EMA 21"}]
        sell_conditions = [{"left": "ema_fast", "op": "crosses_below", "right": "ema_slow", "label": "EMA 9 crosses below EMA 21"}]

    config = {
        "timeframe": timeframe,
        "direction": direction,
        "session": session,
        "indicators": indicators,
        "buy_logic": entry_logic,
        "buy_conditions": buy_conditions if direction in ("BOTH", "LONG") else [],
        "sell_logic": entry_logic,
        "sell_conditions": sell_conditions if direction in ("BOTH", "SHORT") else [],
        "sl_pct": sl_pct,
        "tp_pct": tp_pct,
        "trailing_stop_pct": trailing_pct,
        "risk_per_trade_pct": risk_pct,
    }
    dna_hash = compute_strategy_dna(config)

    name = strategy_name or "ApexPilot Custom Strategy"
    buy_txt = " + ".join(c["label"] for c in config["buy_conditions"]) or "Disabled"
    sell_txt = " + ".join(c["label"] for c in config["sell_conditions"]) or "Disabled"

    explanation_en = (
        f"Strategy '{name}' trades on the {timeframe} timeframe ({session}). "
        f"LONG Entry: {buy_txt}. SHORT Entry: {sell_txt}. "
        f"Risk controls: Stop-Loss {sl_pct}%, Take-Profit {tp_pct}%"
        + (f", Trailing Stop {trailing_pct}%" if trailing_pct else "")
        + f", Risk per trade {risk_pct}%."
    )
    explanation_hi = (
        f"'{name}' strategy {timeframe} timeframe ({session}) par kaam karti hai. "
        f"BUY (Long) tab lega jab: {buy_txt}. "
        f"SELL (Short) tab lega jab: {sell_txt}. "
        f"Har trade par Stop-Loss {sl_pct}% aur Take-Profit {tp_pct}% rahega"
        + (f" (Trailing Stop {trailing_pct}%)" if trailing_pct else "")
        + f", aur har trade mein sirf {risk_pct}% capital risk hoga."
    )

    return {
        "name": name,
        "is_valid": is_valid,
        "needs_clarification": not is_valid,
        "missing_fields": missing_fields,
        "clarifying_questions": questions,
        "dna_hash": dna_hash,
        "config": config,
        "explanation_en": explanation_en,
        "explanation_hi": explanation_hi,
    }
