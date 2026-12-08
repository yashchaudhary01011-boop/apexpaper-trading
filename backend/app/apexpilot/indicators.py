"""Pure Python technical indicator and Smart Money Concepts (SMC) library.

All functions compute series aligned 1:1 with the input `candles` list,
without any future-candle look-ahead.
"""
import math
from typing import Dict, List, Optional
from app.market_data.base import NormalizedCandle


def ema_series(values: List[float], period: int) -> List[Optional[float]]:
    out: List[Optional[float]] = [None] * len(values)
    if len(values) < period or period <= 0:
        return out
    k = 2.0 / (period + 1)
    cur = sum(values[:period]) / period
    out[period - 1] = cur
    for i in range(period, len(values)):
        cur = values[i] * k + cur * (1.0 - k)
        out[i] = cur
    return out


def sma_series(values: List[float], period: int) -> List[Optional[float]]:
    out: List[Optional[float]] = [None] * len(values)
    if len(values) < period or period <= 0:
        return out
    running = sum(values[:period])
    out[period - 1] = running / period
    for i in range(period, len(values)):
        running += values[i] - values[i - period]
        out[i] = running / period
    return out


def rsi_series(closes: List[float], period: int = 14) -> List[Optional[float]]:
    out: List[Optional[float]] = [None] * len(closes)
    if len(closes) <= period:
        return out
    gains = 0.0
    losses = 0.0
    for i in range(1, period + 1):
        d = closes[i] - closes[i - 1]
        if d >= 0:
            gains += d
        else:
            losses += abs(d)
    avg_g = gains / period
    avg_l = losses / period
    rs = (avg_g / avg_l) if avg_l > 0 else 100.0
    out[period] = 100.0 - (100.0 / (1.0 + rs))
    for i in range(period + 1, len(closes)):
        d = closes[i] - closes[i - 1]
        g = d if d > 0 else 0.0
        l = abs(d) if d < 0 else 0.0
        avg_g = (avg_g * (period - 1) + g) / period
        avg_l = (avg_l * (period - 1) + l) / period
        rs = (avg_g / avg_l) if avg_l > 0 else 100.0
        out[i] = 100.0 - (100.0 / (1.0 + rs))
    return out


def macd_series(
    closes: List[float], fast: int = 12, slow: int = 26, signal: int = 9
) -> tuple[List[Optional[float]], List[Optional[float]]]:
    ef = ema_series(closes, fast)
    es = ema_series(closes, slow)
    macd_line: List[Optional[float]] = [None] * len(closes)
    valid_vals: List[float] = []
    valid_idx: List[int] = []
    for i in range(len(closes)):
        if ef[i] is not None and es[i] is not None:
            val = ef[i] - es[i]  # type: ignore[operator]
            macd_line[i] = val
            valid_vals.append(val)
            valid_idx.append(i)
    sig_line: List[Optional[float]] = [None] * len(closes)
    sig_raw = ema_series(valid_vals, signal)
    for k, idx in enumerate(valid_idx):
        sig_line[idx] = sig_raw[k]
    return macd_line, sig_line


def bollinger_series(
    closes: List[float], period: int = 20, mult: float = 2.0
) -> tuple[List[Optional[float]], List[Optional[float]], List[Optional[float]]]:
    n = len(closes)
    upper: List[Optional[float]] = [None] * n
    mid: List[Optional[float]] = [None] * n
    lower: List[Optional[float]] = [None] * n
    if n < period:
        return upper, mid, lower
    for i in range(period - 1, n):
        sl = closes[i - period + 1 : i + 1]
        m = sum(sl) / period
        var = sum((x - m) ** 2 for x in sl) / period
        sd = math.sqrt(var)
        mid[i] = m
        upper[i] = m + mult * sd
        lower[i] = m - mult * sd
    return upper, mid, lower


def vwap_series(candles: List[NormalizedCandle]) -> List[Optional[float]]:
    out: List[Optional[float]] = []
    cum_pv = 0.0
    cum_v = 0.0
    for c in candles:
        tp = (c.high + c.low + c.close) / 3.0
        v = c.volume if c.volume > 0 else 1.0
        cum_pv += tp * v
        cum_v += v
        out.append(cum_pv / cum_v)
    return out


def atr_series(candles: List[NormalizedCandle], period: int = 14) -> List[Optional[float]]:
    n = len(candles)
    out: List[Optional[float]] = [None] * n
    if n < period + 1:
        return out
    trs: List[float] = [candles[0].high - candles[0].low]
    for i in range(1, n):
        tr = max(
            candles[i].high - candles[i].low,
            abs(candles[i].high - candles[i - 1].close),
            abs(candles[i].low - candles[i - 1].close),
        )
        trs.append(tr)
    cur = sum(trs[1 : period + 1]) / period
    out[period] = cur
    for i in range(period + 1, n):
        cur = (cur * (period - 1) + trs[i]) / period
        out[i] = cur
    return out


def supertrend_series(
    candles: List[NormalizedCandle], period: int = 10, mult: float = 3.0
) -> tuple[List[Optional[float]], List[Optional[int]]]:
    """Return (supertrend_value, direction: 1=bullish, -1=bearish)."""
    n = len(candles)
    st: List[Optional[float]] = [None] * n
    direction: List[Optional[int]] = [None] * n
    atr = atr_series(candles, period)
    final_upper = [0.0] * n
    final_lower = [0.0] * n
    for i in range(n):
        if atr[i] is None:
            continue
        hl2 = (candles[i].high + candles[i].low) / 2.0
        bu = hl2 + mult * atr[i]  # type: ignore[operator]
        bl = hl2 - mult * atr[i]  # type: ignore[operator]
        if i == 0 or st[i - 1] is None:
            final_upper[i] = bu
            final_lower[i] = bl
            direction[i] = 1 if candles[i].close >= hl2 else -1
            st[i] = final_lower[i] if direction[i] == 1 else final_upper[i]
            continue

        prev_close = candles[i - 1].close
        final_upper[i] = bu if (bu < final_upper[i - 1] or prev_close > final_upper[i - 1]) else final_upper[i - 1]
        final_lower[i] = bl if (bl > final_lower[i - 1] or prev_close < final_lower[i - 1]) else final_lower[i - 1]

        prev_dir = direction[i - 1] or 1
        if prev_dir == 1:
            direction[i] = -1 if candles[i].close < final_lower[i] else 1
        else:
            direction[i] = 1 if candles[i].close > final_upper[i] else -1
        st[i] = final_lower[i] if direction[i] == 1 else final_upper[i]
    return st, direction


def compute_indicator_snapshot(candles: List[NormalizedCandle], params: Dict) -> Dict[str, Optional[float]]:
    """Compute latest-bar indicator & SMC features using only `candles` (no look-ahead)."""
    n = len(candles)
    if n < 5:
        return {}
    closes = [c.close for c in candles]
    last = candles[-1]
    prev = candles[-2]

    ema_fast_p = int(params.get("ema_fast", 9))
    ema_slow_p = int(params.get("ema_slow", 21))
    ema_mid_p = int(params.get("ema_mid", 20))
    ema_trend_p = int(params.get("ema_trend", 50))
    ema_long_p = int(params.get("ema_long", 200))
    sma_p = int(params.get("sma_period", 20))
    rsi_p = int(params.get("rsi_period", 14))
    bb_p = int(params.get("bb_period", 20))
    bb_mult = float(params.get("bb_mult", 2.0))
    st_p = int(params.get("st_period", 10))
    st_mult = float(params.get("st_mult", 3.0))
    atr_p = int(params.get("atr_period", 14))
    sr_lookback = int(params.get("sr_lookback", 20))

    ef = ema_series(closes, ema_fast_p)
    es = ema_series(closes, ema_slow_p)
    em = ema_series(closes, ema_mid_p)
    et = ema_series(closes, ema_trend_p)
    el = ema_series(closes, ema_long_p)
    sma_s = sma_series(closes, sma_p)
    rsi = rsi_series(closes, rsi_p)
    macd_l, macd_s = macd_series(closes)
    bb_u, bb_m, bb_l = bollinger_series(closes, bb_p, bb_mult)
    vwap = vwap_series(candles)
    atr = atr_series(candles, atr_p)
    st_val, st_dir = supertrend_series(candles, st_p, st_mult)

    # Support / Resistance from prior `sr_lookback` bars (excluding current bar!)
    look = candles[max(0, n - 1 - sr_lookback) : n - 1]
    res_level = max(c.high for c in look) if look else last.high
    sup_level = min(c.low for c in look) if look else last.low

    # Previous Day High / Low approximation (prior 24-bar window if intraday)
    pd_win = candles[max(0, n - 25) : n - 1]
    pdh = max(c.high for c in pd_win) if pd_win else last.high
    pdl = min(c.low for c in pd_win) if pd_win else last.low

    # Liquidity Sweep: wick pierces prior low/high and closes back inside
    bull_sweep = 1.0 if (last.low < sup_level and last.close > sup_level) else 0.0
    bear_sweep = 1.0 if (last.high > res_level and last.close < res_level) else 0.0

    # BOS / CHOCH: close breaks prior swing high/low
    bos_bull = 1.0 if (prev.close <= res_level and last.close > res_level) else 0.0
    bos_bear = 1.0 if (prev.close >= sup_level and last.close < sup_level) else 0.0

    # Fair Value Gap (3-candle FVG ending at last bar)
    fvg_bull = 1.0 if (n >= 3 and candles[-1].low > candles[-3].high) else 0.0
    fvg_bear = 1.0 if (n >= 3 and candles[-1].high < candles[-3].low) else 0.0

    # Order Block (strong impulse away from opposite candle)
    ob_bull = 1.0 if (n >= 3 and candles[-2].close < candles[-2].open and last.close > candles[-2].high) else 0.0
    ob_bear = 1.0 if (n >= 3 and candles[-2].close > candles[-2].open and last.close < candles[-2].low) else 0.0

    return {
        "close": last.close,
        "prev_close": prev.close,
        "open": last.open,
        "high": last.high,
        "low": last.low,
        "volume": last.volume,
        "prev_volume": prev.volume,
        "sma": sma_s[-1],
        "prev_sma": sma_s[-2],
        "ema_fast": ef[-1],
        "prev_ema_fast": ef[-2],
        "ema_slow": es[-1],
        "prev_ema_slow": es[-2],
        "ema_mid": em[-1],
        "prev_ema_mid": em[-2],
        "ema_trend": et[-1],
        "prev_ema_trend": et[-2],
        "ema_long": el[-1],
        "rsi": rsi[-1],
        "prev_rsi": rsi[-2],
        "macd": macd_l[-1],
        "prev_macd": macd_l[-2],
        "macd_signal": macd_s[-1],
        "prev_macd_signal": macd_s[-2],
        "bb_upper": bb_u[-1],
        "bb_mid": bb_m[-1],
        "bb_lower": bb_l[-1],
        "vwap": vwap[-1],
        "prev_vwap": vwap[-2],
        "atr": atr[-1],
        "supertrend": st_val[-1],
        "st_dir": float(st_dir[-1]) if st_dir[-1] is not None else None,
        "prev_st_dir": float(st_dir[-2]) if st_dir[-2] is not None else None,
        "resistance": res_level,
        "support": sup_level,
        "pdh": pdh,
        "pdl": pdl,
        "bull_sweep": bull_sweep,
        "bear_sweep": bear_sweep,
        "bos_bull": bos_bull,
        "bos_bear": bos_bear,
        "fvg_bull": fvg_bull,
        "fvg_bear": fvg_bear,
        "ob_bull": ob_bull,
        "ob_bear": ob_bear,
    }
