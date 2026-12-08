"""15 Ready-to-Use Pre-Built Trading Strategies for ApexPilot AI."""
from typing import Any, Dict, List


PREBUILT_STRATEGIES: List[Dict[str, Any]] = [
    {
        "id": "prebuilt-ema-9-21",
        "name": "EMA 9/21 Crossover",
        "category": "Trend / Momentum",
        "description": "Classic fast/slow exponential moving average crossover for momentum entries.",
        "config": {
            "timeframe": "15m",
            "direction": "BOTH",
            "session": "24/7",
            "indicators": {"ema_fast": 9, "ema_slow": 21},
            "buy_conditions": [
                {"left": "ema_fast", "op": "crosses_above", "right": "ema_slow", "label": "EMA 9 crosses above EMA 21"}
            ],
            "sell_conditions": [
                {"left": "ema_fast", "op": "crosses_below", "right": "ema_slow", "label": "EMA 9 crosses below EMA 21"}
            ],
            "sl_pct": 1.2,
            "tp_pct": 2.4,
            "trailing_stop_pct": None,
            "risk_per_trade_pct": 1.0,
        },
    },
    {
        "id": "prebuilt-ema-20-50",
        "name": "EMA 20/50 Trend Following",
        "category": "Trend Following",
        "description": "Medium-term swing trend-following strategy using 20 and 50 EMAs.",
        "config": {
            "timeframe": "1h",
            "direction": "BOTH",
            "session": "24/7",
            "indicators": {"ema_mid": 20, "ema_trend": 50},
            "buy_conditions": [
                {"left": "ema_mid", "op": "crosses_above", "right": "ema_trend", "label": "EMA 20 crosses above EMA 50"}
            ],
            "sell_conditions": [
                {"left": "ema_mid", "op": "crosses_below", "right": "ema_trend", "label": "EMA 20 crosses below EMA 50"}
            ],
            "sl_pct": 1.8,
            "tp_pct": 3.6,
            "trailing_stop_pct": 1.5,
            "risk_per_trade_pct": 1.0,
        },
    },
    {
        "id": "prebuilt-ema-9-21-200",
        "name": "EMA 9/21/200",
        "category": "Trend Filter",
        "description": "EMA 9/21 crossover filtered by the 200 EMA macro trend.",
        "config": {
            "timeframe": "15m",
            "direction": "BOTH",
            "session": "24/7",
            "indicators": {"ema_fast": 9, "ema_slow": 21, "ema_long": 200},
            "buy_conditions": [
                {"left": "ema_fast", "op": "crosses_above", "right": "ema_slow", "label": "EMA 9 crosses above EMA 21"},
                {"left": "close", "op": ">", "right": "ema_long", "label": "Price above EMA 200"},
            ],
            "sell_conditions": [
                {"left": "ema_fast", "op": "crosses_below", "right": "ema_slow", "label": "EMA 9 crosses below EMA 21"},
                {"left": "close", "op": "<", "right": "ema_long", "label": "Price below EMA 200"},
            ],
            "sl_pct": 1.5,
            "tp_pct": 3.0,
            "trailing_stop_pct": None,
            "risk_per_trade_pct": 1.0,
        },
    },
    {
        "id": "prebuilt-supertrend",
        "name": "Supertrend",
        "category": "Trend Following",
        "description": "ATR-based Supertrend direction flip strategy with trailing stop protection.",
        "config": {
            "timeframe": "15m",
            "direction": "BOTH",
            "session": "24/7",
            "indicators": {"st_period": 10, "st_mult": 3.0},
            "buy_conditions": [
                {"left": "st_dir", "op": "==", "right": 1, "label": "Supertrend Bullish"},
                {"left": "prev_st_dir", "op": "==", "right": -1, "label": "Flipped from Bearish"},
            ],
            "sell_conditions": [
                {"left": "st_dir", "op": "==", "right": -1, "label": "Supertrend Bearish"},
                {"left": "prev_st_dir", "op": "==", "right": 1, "label": "Flipped from Bullish"},
            ],
            "sl_pct": 1.5,
            "tp_pct": 3.0,
            "trailing_stop_pct": 1.2,
            "risk_per_trade_pct": 1.0,
        },
    },
    {
        "id": "prebuilt-rsi-reversal",
        "name": "RSI Reversal",
        "category": "Mean Reversion",
        "description": "Buys oversold RSI recovery (<30) and shorts overbought RSI rejection (>70).",
        "config": {
            "timeframe": "15m",
            "direction": "BOTH",
            "session": "24/7",
            "indicators": {"rsi_period": 14},
            "buy_conditions": [
                {"left": "rsi", "op": "crosses_above", "right": 30, "label": "RSI crosses above 30"}
            ],
            "sell_conditions": [
                {"left": "rsi", "op": "crosses_below", "right": 70, "label": "RSI crosses below 70"}
            ],
            "sl_pct": 1.2,
            "tp_pct": 2.4,
            "trailing_stop_pct": None,
            "risk_per_trade_pct": 1.0,
        },
    },
    {
        "id": "prebuilt-macd-crossover",
        "name": "MACD Crossover",
        "category": "Momentum",
        "description": "MACD line crossing above/below its 9-period signal line.",
        "config": {
            "timeframe": "15m",
            "direction": "BOTH",
            "session": "24/7",
            "indicators": {},
            "buy_conditions": [
                {"left": "macd", "op": "crosses_above", "right": "macd_signal", "label": "MACD crosses above Signal"}
            ],
            "sell_conditions": [
                {"left": "macd", "op": "crosses_below", "right": "macd_signal", "label": "MACD crosses below Signal"}
            ],
            "sl_pct": 1.5,
            "tp_pct": 3.0,
            "trailing_stop_pct": None,
            "risk_per_trade_pct": 1.0,
        },
    },
    {
        "id": "prebuilt-bollinger-bands",
        "name": "Bollinger Bands",
        "category": "Volatility / Reversion",
        "description": "Mean-reversion bounces from lower/upper Bollinger Bands (20, 2.0).",
        "config": {
            "timeframe": "15m",
            "direction": "BOTH",
            "session": "24/7",
            "indicators": {"bb_period": 20, "bb_mult": 2.0, "rsi_period": 14},
            "buy_conditions": [
                {"left": "close", "op": "<", "right": "bb_lower", "label": "Close below Lower BB"},
                {"left": "rsi", "op": "<", "right": 40, "label": "RSI < 40"},
            ],
            "sell_conditions": [
                {"left": "close", "op": ">", "right": "bb_upper", "label": "Close above Upper BB"},
                {"left": "rsi", "op": ">", "right": 60, "label": "RSI > 60"},
            ],
            "sl_pct": 1.2,
            "tp_pct": 2.2,
            "trailing_stop_pct": None,
            "risk_per_trade_pct": 1.0,
        },
    },
    {
        "id": "prebuilt-vwap",
        "name": "VWAP Strategy",
        "category": "Intraday Institutional",
        "description": "Intraday VWAP reclaim and rejection strategy.",
        "config": {
            "timeframe": "5m",
            "direction": "BOTH",
            "session": "24/7",
            "indicators": {},
            "buy_conditions": [
                {"left": "close", "op": "crosses_above", "right": "vwap", "label": "Price crosses above VWAP"}
            ],
            "sell_conditions": [
                {"left": "close", "op": "crosses_below", "right": "vwap", "label": "Price crosses below VWAP"}
            ],
            "sl_pct": 0.8,
            "tp_pct": 1.6,
            "trailing_stop_pct": None,
            "risk_per_trade_pct": 1.0,
        },
    },
    {
        "id": "prebuilt-sr-breakout",
        "name": "Support and Resistance Breakout",
        "category": "Breakout",
        "description": "Breaks above 20-bar resistance or below 20-bar support with momentum.",
        "config": {
            "timeframe": "15m",
            "direction": "BOTH",
            "session": "24/7",
            "indicators": {"sr_lookback": 20},
            "buy_conditions": [
                {"left": "close", "op": ">", "right": "resistance", "label": "Breakout above Resistance"}
            ],
            "sell_conditions": [
                {"left": "close", "op": "<", "right": "support", "label": "Breakdown below Support"}
            ],
            "sl_pct": 1.2,
            "tp_pct": 2.5,
            "trailing_stop_pct": 1.0,
            "risk_per_trade_pct": 1.0,
        },
    },
    {
        "id": "prebuilt-pdh-pdl",
        "name": "Previous Day High/Low",
        "category": "Session Breakout",
        "description": "Trades breakouts above Previous Day High (PDH) and breakdowns below PDL.",
        "config": {
            "timeframe": "1h",
            "direction": "BOTH",
            "session": "24/7",
            "indicators": {},
            "buy_conditions": [
                {"left": "close", "op": ">", "right": "pdh", "label": "Price breaks above PDH"}
            ],
            "sell_conditions": [
                {"left": "close", "op": "<", "right": "pdl", "label": "Price breaks below PDL"}
            ],
            "sl_pct": 1.5,
            "tp_pct": 3.0,
            "trailing_stop_pct": None,
            "risk_per_trade_pct": 1.0,
        },
    },
    {
        "id": "prebuilt-liquidity-sweep",
        "name": "Liquidity Sweep",
        "category": "Smart Money (SMC)",
        "description": "Captures stop-hunt wicks below support or above resistance that close back inside.",
        "config": {
            "timeframe": "15m",
            "direction": "BOTH",
            "session": "24/7",
            "indicators": {"sr_lookback": 20},
            "buy_conditions": [
                {"left": "bull_sweep", "op": "==", "right": 1, "label": "Bullish Liquidity Sweep"}
            ],
            "sell_conditions": [
                {"left": "bear_sweep", "op": "==", "right": 1, "label": "Bearish Liquidity Sweep"}
            ],
            "sl_pct": 1.0,
            "tp_pct": 2.5,
            "trailing_stop_pct": None,
            "risk_per_trade_pct": 1.0,
        },
    },
    {
        "id": "prebuilt-bos-choch",
        "name": "BOS and CHOCH",
        "category": "Smart Money (SMC)",
        "description": "Break of Structure / Change of Character swing breakout model.",
        "config": {
            "timeframe": "15m",
            "direction": "BOTH",
            "session": "24/7",
            "indicators": {"sr_lookback": 15},
            "buy_conditions": [
                {"left": "bos_bull", "op": "==", "right": 1, "label": "Bullish BOS / CHOCH"}
            ],
            "sell_conditions": [
                {"left": "bos_bear", "op": "==", "right": 1, "label": "Bearish BOS / CHOCH"}
            ],
            "sl_pct": 1.2,
            "tp_pct": 2.8,
            "trailing_stop_pct": None,
            "risk_per_trade_pct": 1.0,
        },
    },
    {
        "id": "prebuilt-fvg",
        "name": "Fair Value Gap",
        "category": "Smart Money (SMC)",
        "description": "3-candle imbalance Fair Value Gap momentum continuation.",
        "config": {
            "timeframe": "15m",
            "direction": "BOTH",
            "session": "24/7",
            "indicators": {"ema_trend": 50},
            "buy_conditions": [
                {"left": "fvg_bull", "op": "==", "right": 1, "label": "Bullish Fair Value Gap"},
                {"left": "close", "op": ">", "right": "ema_trend", "label": "Above EMA 50"},
            ],
            "sell_conditions": [
                {"left": "fvg_bear", "op": "==", "right": 1, "label": "Bearish Fair Value Gap"},
                {"left": "close", "op": "<", "right": "ema_trend", "label": "Below EMA 50"},
            ],
            "sl_pct": 1.2,
            "tp_pct": 2.4,
            "trailing_stop_pct": None,
            "risk_per_trade_pct": 1.0,
        },
    },
    {
        "id": "prebuilt-order-block",
        "name": "Order Block",
        "category": "Smart Money (SMC)",
        "description": "Institutional order-block engulfing impulse with trend confirmation.",
        "config": {
            "timeframe": "15m",
            "direction": "BOTH",
            "session": "24/7",
            "indicators": {},
            "buy_conditions": [
                {"left": "ob_bull", "op": "==", "right": 1, "label": "Bullish Order Block Impulse"}
            ],
            "sell_conditions": [
                {"left": "ob_bear", "op": "==", "right": 1, "label": "Bearish Order Block Impulse"}
            ],
            "sl_pct": 1.2,
            "tp_pct": 2.6,
            "trailing_stop_pct": None,
            "risk_per_trade_pct": 1.0,
        },
    },
    {
        "id": "prebuilt-ema-vwap-scalp",
        "name": "EMA + VWAP Scalping",
        "category": "Scalping",
        "description": "Fast 5m scalping combining EMA 9/21 alignment with VWAP.",
        "config": {
            "timeframe": "5m",
            "direction": "BOTH",
            "session": "24/7",
            "indicators": {"ema_fast": 9, "ema_slow": 21},
            "buy_conditions": [
                {"left": "ema_fast", "op": ">", "right": "ema_slow", "label": "EMA 9 > EMA 21"},
                {"left": "close", "op": "crosses_above", "right": "vwap", "label": "Price crosses above VWAP"},
            ],
            "sell_conditions": [
                {"left": "ema_fast", "op": "<", "right": "ema_slow", "label": "EMA 9 < EMA 21"},
                {"left": "close", "op": "crosses_below", "right": "vwap", "label": "Price crosses below VWAP"},
            ],
            "sl_pct": 0.6,
            "tp_pct": 1.2,
            "trailing_stop_pct": None,
            "risk_per_trade_pct": 0.75,
        },
    },
]
