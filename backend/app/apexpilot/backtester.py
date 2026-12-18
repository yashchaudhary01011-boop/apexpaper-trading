"""ApexPilot Realistic Backtester, Out-of-Sample, Walk-Forward & Robustness Engine.

Strictly causal (zero look-ahead bias): bar `i` signals are evaluated using only
`candles[:i+1]` and filled with spread + slippage + commission.
"""
import math
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

import httpx

from app.apexpilot.backtest_analytics import (
    classify_market_regimes,
    compute_extended_metrics,
    run_monte_carlo,
)
from app.apexpilot.rule_engine import compute_sl_tp_prices, evaluate_strategy_on_candles
from app.market_data.base import NormalizedCandle
from app.market_data.manager import market_data_manager

_TF_SECONDS = {
    "1m": 60,
    "5m": 300,
    "15m": 900,
    "1h": 3600,
    "4h": 14400,
    "1d": 86400,
}


async def _fetch_binance_paginated(
    provider_symbol: str, symbol: str, timeframe: str, target_bars: int
) -> List[NormalizedCandle]:
    interval = timeframe if timeframe in _TF_SECONDS else "15m"
    all_rows: List[NormalizedCandle] = []
    end_ms: Optional[int] = None
    pages = max(1, min(3, math.ceil(target_bars / 1000)))
    async with httpx.AsyncClient(timeout=10.0) as client:
        for _ in range(pages):
            params: Dict[str, Any] = {"symbol": provider_symbol, "interval": interval, "limit": 1000}
            if end_ms is not None:
                params["endTime"] = end_ms
            resp = await client.get("https://api.binance.com/api/v3/klines", params=params)
            resp.raise_for_status()
            rows = resp.json()
            if not rows:
                break
            chunk = [
                NormalizedCandle(
                    symbol=symbol,
                    timeframe=timeframe,
                    time=int(r[0] // 1000),
                    open=float(r[1]),
                    high=float(r[2]),
                    low=float(r[3]),
                    close=float(r[4]),
                    volume=float(r[5]),
                )
                for r in rows
            ]
            all_rows = chunk + all_rows
            end_ms = int(rows[0][0]) - 1
            if len(rows) < 1000:
                break
    # Deduplicate by timestamp preserving chronological order
    seen = set()
    unique = []
    for c in sorted(all_rows, key=lambda x: x.time):
        if c.time not in seen:
            seen.add(c.time)
            unique.append(c)
    return unique[-target_bars:]


async def _fetch_coinbase_paginated(
    symbol: str, timeframe: str, target_bars: int
) -> List[NormalizedCandle]:
    gran = _TF_SECONDS.get(timeframe, 900)
    if gran == 14400:
        gran = 3600  # Coinbase supports 3600s, aggregate or use 3600s
    all_rows: List[NormalizedCandle] = []
    end_ts = int(datetime.now(timezone.utc).timestamp())
    pages = max(1, min(4, math.ceil(target_bars / 300)))
    async with httpx.AsyncClient(timeout=10.0) as client:
        for _ in range(pages):
            start_ts = end_ts - 300 * gran
            resp = await client.get(
                f"https://api.exchange.coinbase.com/products/{symbol}/candles",
                params={
                    "granularity": gran,
                    "start": datetime.fromtimestamp(start_ts, tz=timezone.utc).isoformat(),
                    "end": datetime.fromtimestamp(end_ts, tz=timezone.utc).isoformat(),
                },
            )
            resp.raise_for_status()
            rows = resp.json()
            if not rows:
                break
            for r in rows:
                all_rows.append(
                    NormalizedCandle(
                        symbol=symbol,
                        timeframe=timeframe,
                        time=int(r[0]),
                        open=float(r[3]),
                        high=float(r[2]),
                        low=float(r[1]),
                        close=float(r[4]),
                        volume=float(r[5]),
                    )
                )
            end_ts = start_ts - 1
            if len(rows) < 250:
                break
    seen = set()
    unique = []
    for c in sorted(all_rows, key=lambda x: x.time):
        if c.time not in seen:
            seen.add(c.time)
            unique.append(c)
    return unique[-target_bars:]


async def _get_backtest_candles(
    symbol: str, timeframe: str, lookback_days: int = 365
) -> Tuple[List[NormalizedCandle], str]:
    """Fetch genuine historical candles up to `lookback_days` without mixing synthetic data."""
    inst = market_data_manager.get_instrument(symbol)
    step = _TF_SECONDS.get(timeframe, 900)
    bars_per_day = max(1, 86400 // step)
    target_bars = min(2000, max(120, lookback_days * bars_per_day))
    cutoff_ts = int(datetime.now(timezone.utc).timestamp()) - (lookback_days * 86400)

    if inst and inst.asset_class == "crypto":
        # 1. Try Binance REST (paginated up to 2000 real bars)
        try:
            candles = await _fetch_binance_paginated(inst.provider_symbol, inst.symbol, timeframe, target_bars)
            candles = [c for c in candles if c.time >= cutoff_ts] or candles
            if len(candles) >= 35:
                return candles, "REAL_BINANCE_HISTORICAL"
        except Exception:
            pass

        # 2. Try Coinbase Exchange REST (cloud-safe, paginated up to 1200 real bars)
        try:
            candles = await _fetch_coinbase_paginated(inst.symbol, timeframe, target_bars)
            candles = [c for c in candles if c.time >= cutoff_ts] or candles
            if len(candles) >= 35:
                return candles, "REAL_COINBASE_HISTORICAL"
        except Exception:
            pass

    elif inst:
        # Multi-asset genuine historical fetch (Yahoo Finance supports 1y for 1h/4h/1d, 60d for 15m/5m)
        try:
            multi = market_data_manager._multi_asset_provider
            candles = await multi.fetch_historical_candles(inst, timeframe, target_bars)
            candles = [c for c in candles if c.time >= cutoff_ts] or candles
            if len(candles) >= 35:
                return candles, "REAL_MULTI_ASSET_HISTORICAL"
        except Exception:
            pass

    # Fallback to MarketDataManager cache (e.g. unit tests seeding candles directly or offline mode)
    cached = await market_data_manager.get_candles(symbol, timeframe, target_bars)
    if cached:
        filtered = [c for c in cached if c.time >= cutoff_ts] or cached
        is_sim = (
            inst
            and inst.asset_class == "crypto"
            and not market_data_manager._active_provider.is_live
        )
        return filtered, ("SIMULATED_OFFLINE_ONLY" if is_sim else "REAL_CACHED_HISTORICAL")

    return [], "NO_HISTORICAL_DATA"


def _slice_htf_for_window(
    htf_candles: Optional[Any],
    entry_slice: List[NormalizedCandle],
    entry_tf: str,
    htf_tf: Optional[str] = None,
) -> Optional[Any]:
    """Causally slice HTF candles (single list or dict of {tf: candles}) to exclude bars closing after entry window."""
    if not htf_candles or not entry_slice:
        return htf_candles
    entry_sec = _TF_SECONDS.get(entry_tf, 900)
    max_close_ts = entry_slice[-1].time + entry_sec
    if isinstance(htf_candles, dict):
        return {
            tf: [c for c in bars if (c.time + _TF_SECONDS.get(tf, 3600)) <= max_close_ts]
            for tf, bars in htf_candles.items()
        }
    htf_sec = _TF_SECONDS.get(htf_tf or "1h", 3600)
    return [c for c in htf_candles if (c.time + htf_sec) <= max_close_ts]


def _simulate_candles_slice(
    config: Dict[str, Any],
    symbol: str,
    candles: List[NormalizedCandle],
    initial_capital: float,
    risk_per_trade_pct: float,
    leverage: float,
    spread_bps: float,
    commission_bps: float,
    slippage_bps: float,
    htf_candles: Optional[List[NormalizedCandle]] = None,
) -> Dict[str, Any]:
    if len(candles) < 35:
        return {
            "trades": [],
            "equity_curve": [{"time": candles[0].time if candles else 0, "equity": initial_capital}],
            "net_pnl": 0.0,
            "return_pct": 0.0,
            "max_dd_pct": 0.0,
            "max_dd_usd": 0.0,
        }

    sl_pct = float(config.get("sl_pct", 1.5))
    tp_pct = float(config.get("tp_pct", 3.0))
    trailing_pct = config.get("trailing_stop_pct")
    trailing_pct = float(trailing_pct) if trailing_pct else None

    balance = initial_capital
    peak = initial_capital
    max_dd_pct = 0.0
    max_dd_usd = 0.0
    equity_curve: List[Dict[str, Any]] = [{"time": candles[30].time, "equity": round(balance, 2)}]
    trades: List[Dict[str, Any]] = []

    open_pos: Optional[Dict[str, Any]] = None
    half_spread = (spread_bps / 10000.0) / 2.0
    slip_mult = slippage_bps / 10000.0
    comm_mult = commission_bps / 10000.0

    python_signals: Optional[Dict[int, Tuple[Optional[str], Dict[str, Any], str]]] = None
    if config.get("python_code"):
        from app.apexpilot.code_sandbox import evaluate_python_series_in_sandbox
        py_batch = evaluate_python_series_in_sandbox(
            config["python_code"],
            candles,
            config.get("indicators", {}),
            list(range(30, len(candles) - 1)),
            timeout_sec=12.0,
        )
        python_signals = {}
        direction_cfg = str(config.get("direction", "BOTH")).upper()
        snaps_map = py_batch.get("snapshots") or {}
        for item in py_batch.get("results") or []:
            idx_k = int(item["index"])
            s_val = item.get("signal")
            if direction_cfg == "LONG" and s_val == "SELL":
                s_val = None
            elif direction_cfg == "SHORT" and s_val == "BUY":
                s_val = None
            python_signals[idx_k] = (s_val, snaps_map.get(str(idx_k), {}), str(item.get("reason") or "Python Code Lab"))

    for i in range(30, len(candles) - 1):
        bar = candles[i]
        next_bar = candles[i + 1]

        # 1. Manage open position on `bar`
        if open_pos is not None:
            side = open_pos["side"]
            entry = open_pos["entry"]
            qty = open_pos["qty"]
            sl = open_pos["sl"]
            tp = open_pos["tp"]
            exit_price: Optional[float] = None
            close_reason = ""

            # Update trailing stop on current bar before checking hit
            if trailing_pct:
                if side == "BUY":
                    if bar.high > open_pos["extreme"]:
                        open_pos["extreme"] = bar.high
                        open_pos["trail"] = max(open_pos["trail"], bar.high * (1.0 - trailing_pct / 100.0))
                else:
                    if bar.low < open_pos["extreme"]:
                        open_pos["extreme"] = bar.low
                        open_pos["trail"] = min(open_pos["trail"], bar.low * (1.0 + trailing_pct / 100.0))

            if side == "BUY":
                if bar.low <= sl:
                    stop_ref = min(bar.open, sl)
                    exit_price = stop_ref * (1.0 - half_spread - slip_mult)
                    close_reason = "SL"
                elif open_pos.get("trail") and bar.low <= open_pos["trail"]:
                    stop_ref = min(bar.open, open_pos["trail"])
                    exit_price = stop_ref * (1.0 - half_spread - slip_mult)
                    close_reason = "TRAILING_STOP"
                elif open_pos.get("tp_targets"):
                    for tgt in open_pos["tp_targets"]:
                        t_idx = tgt["index"]
                        if t_idx in open_pos["executed_tps"]:
                            continue
                        if bar.high >= tgt["price"] and open_pos["qty"] > 0:
                            is_last = t_idx == open_pos["tp_targets"][-1]["index"]
                            part_qty = open_pos["qty"] if is_last else min(open_pos["qty"], round(open_pos["orig_qty"] * (tgt["close_pct"] / 100.0), 6))
                            if part_qty > 0:
                                part_px = max(bar.open, tgt["price"]) * (1.0 - half_spread)
                                part_fee = part_px * part_qty * comm_mult
                                part_gross = (part_px - entry) * part_qty
                                balance += part_gross - part_fee
                                open_pos["partial_net"] += part_gross - part_fee
                                open_pos["partial_fees"] += part_fee
                                open_pos["qty"] = round(max(0.0, open_pos["qty"] - part_qty), 6)
                                open_pos["executed_tps"].add(t_idx)
                                open_pos["partial_exits"].append({"target": t_idx + 1, "qty": part_qty, "price": round(part_px, 4), "time": bar.time})
                                if open_pos["qty"] <= 1e-8:
                                    exit_price = part_px
                                    close_reason = f"TP{t_idx + 1}"
                                    qty = 0.0
                                    break
                elif bar.high >= tp:
                    exit_price = tp * (1.0 - half_spread)
                    close_reason = "TP"
            else:
                if bar.high >= sl:
                    stop_ref = max(bar.open, sl)
                    exit_price = stop_ref * (1.0 + half_spread + slip_mult)
                    close_reason = "SL"
                elif open_pos.get("trail") and bar.high >= open_pos["trail"]:
                    stop_ref = max(bar.open, open_pos["trail"])
                    exit_price = stop_ref * (1.0 + half_spread + slip_mult)
                    close_reason = "TRAILING_STOP"
                elif open_pos.get("tp_targets"):
                    for tgt in open_pos["tp_targets"]:
                        t_idx = tgt["index"]
                        if t_idx in open_pos["executed_tps"]:
                            continue
                        if bar.low <= tgt["price"] and open_pos["qty"] > 0:
                            is_last = t_idx == open_pos["tp_targets"][-1]["index"]
                            part_qty = open_pos["qty"] if is_last else min(open_pos["qty"], round(open_pos["orig_qty"] * (tgt["close_pct"] / 100.0), 6))
                            if part_qty > 0:
                                part_px = min(bar.open, tgt["price"]) * (1.0 + half_spread)
                                part_fee = part_px * part_qty * comm_mult
                                part_gross = (entry - part_px) * part_qty
                                balance += part_gross - part_fee
                                open_pos["partial_net"] += part_gross - part_fee
                                open_pos["partial_fees"] += part_fee
                                open_pos["qty"] = round(max(0.0, open_pos["qty"] - part_qty), 6)
                                open_pos["executed_tps"].add(t_idx)
                                open_pos["partial_exits"].append({"target": t_idx + 1, "qty": part_qty, "price": round(part_px, 4), "time": bar.time})
                                if open_pos["qty"] <= 1e-8:
                                    exit_price = part_px
                                    close_reason = f"TP{t_idx + 1}"
                                    qty = 0.0
                                    break
                elif bar.low <= tp:
                    exit_price = tp * (1.0 + half_spread)
                    close_reason = "TP"

            if exit_price is not None:
                rem_qty = open_pos["qty"]
                gross = ((exit_price - entry) * rem_qty if side == "BUY" else (entry - exit_price) * rem_qty) if rem_qty > 0 else 0.0
                exit_fee = (exit_price * rem_qty * comm_mult) if rem_qty > 0 else 0.0
                net_pnl = open_pos.get("partial_net", 0.0) + gross - open_pos["entry_fee"] - exit_fee
                if rem_qty > 0:
                    balance += gross - exit_fee
                peak = max(peak, balance)
                dd_usd = max(0.0, peak - balance)
                dd_pct = (dd_usd / peak * 100.0) if peak > 0 else 0.0
                max_dd_usd = max(max_dd_usd, dd_usd)
                max_dd_pct = max(max_dd_pct, dd_pct)

                risk_usd = abs(entry - sl) * open_pos["orig_qty"]
                rr = round(net_pnl / risk_usd, 2) if risk_usd > 0 else 0.0
                trades.append(
                    {
                        "symbol": symbol,
                        "side": "LONG" if side == "BUY" else "SHORT",
                        "qty": round(open_pos["orig_qty"], 6),
                        "entry_price": round(entry, 4),
                        "exit_price": round(exit_price, 4),
                        "entry_time": open_pos["entry_time"],
                        "exit_time": bar.time,
                        "sl_price": round(sl, 4),
                        "tp_price": round(tp, 4),
                        "net_pnl": round(net_pnl, 2),
                        "fees": round(open_pos["entry_fee"] + open_pos.get("partial_fees", 0.0) + exit_fee, 4),
                        "r_multiple": rr,
                        "close_reason": close_reason,
                        "partial_exits": open_pos.get("partial_exits", []),
                        "reason": open_pos["reason"],
                    }
                )
                equity_curve.append({"time": bar.time, "equity": round(balance, 2)})
                open_pos = None
                continue

        # 2. Evaluate causal entry signal using ONLY `candles[max(0, i-120):i+1]`, enter at `next_bar.open`
        if open_pos is None and balance > 10.0:
            if python_signals is not None:
                sig, snap_entry, reason = python_signals.get(i, (None, {}, "No Python signal"))
            else:
                sig, _, snap_entry, reason = evaluate_strategy_on_candles(
                    config,
                    candles[max(0, i - 120) : i + 1],
                    htf_candles=htf_candles,
                )
            if sig in ("BUY", "SELL"):
                raw_open = next_bar.open
                fill_entry = (
                    raw_open * (1.0 + half_spread + slip_mult)
                    if sig == "BUY"
                    else raw_open * (1.0 - half_spread - slip_mult)
                )
                sl_price, tp_price, tp_targets, sl_err = compute_sl_tp_prices(
                    fill_entry, sig, config, atr_value=snap_entry.get("atr")
                )
                if sl_err or sl_price is None or tp_price is None:
                    continue
                sl_dist = abs(fill_entry - sl_price)
                if sl_dist <= 0:
                    continue
                risk_usd = balance * (risk_per_trade_pct / 100.0)
                qty = min((risk_usd / sl_dist), (balance * leverage * 0.9) / fill_entry)
                if qty <= 0:
                    continue
                entry_fee = fill_entry * qty * comm_mult
                balance -= entry_fee
                trail_price = (
                    (fill_entry * (1.0 - trailing_pct / 100.0) if sig == "BUY" else fill_entry * (1.0 + trailing_pct / 100.0))
                    if trailing_pct
                    else None
                )
                open_pos = {
                    "side": sig,
                    "entry": fill_entry,
                    "qty": qty,
                    "orig_qty": qty,
                    "sl": sl_price,
                    "tp": tp_price,
                    "tp_targets": tp_targets,
                    "executed_tps": set(),
                    "partial_exits": [],
                    "partial_net": 0.0,
                    "partial_fees": 0.0,
                    "extreme": fill_entry,
                    "trail": trail_price,
                    "entry_fee": entry_fee,
                    "entry_time": next_bar.time,
                    "reason": reason,
                }

    net_pnl = balance - initial_capital
    return {
        "trades": trades,
        "equity_curve": equity_curve,
        "net_pnl": round(net_pnl, 2),
        "return_pct": round((net_pnl / initial_capital) * 100.0, 2) if initial_capital > 0 else 0.0,
        "max_dd_pct": round(max_dd_pct, 2),
        "max_dd_usd": round(max_dd_usd, 2),
    }


def _compute_stats(trades: List[Dict[str, Any]], initial_capital: float, max_dd_pct: float, max_dd_usd: float) -> Dict[str, Any]:
    total = len(trades)
    wins = [t for t in trades if t["net_pnl"] > 0]
    losses = [t for t in trades if t["net_pnl"] <= 0]
    gp = sum(t["net_pnl"] for t in wins)
    gl = abs(sum(t["net_pnl"] for t in losses))
    net = sum(t["net_pnl"] for t in trades)
    wr = (len(wins) / total * 100.0) if total > 0 else 0.0
    pf = (gp / gl) if gl > 0 else (9.99 if gp > 0 else 0.0)
    avg_w = (gp / len(wins)) if wins else 0.0
    avg_l = (gl / len(losses)) if losses else 0.0
    exp = ((wr / 100.0) * avg_w) - ((1.0 - wr / 100.0) * avg_l)
    avg_rr = (sum(t["r_multiple"] for t in trades) / total) if total > 0 else 0.0

    # Sharpe Ratio from per-trade returns
    sharpe = 0.0
    if total >= 2:
        rets = [t["net_pnl"] / initial_capital for t in trades]
        mean_r = sum(rets) / total
        std_r = math.sqrt(sum((r - mean_r) ** 2 for r in rets) / (total - 1))
        if std_r > 0:
            sharpe = round((mean_r / std_r) * math.sqrt(total), 2)

    return {
        "total_trades": total,
        "winning_trades": len(wins),
        "losing_trades": len(losses),
        "win_rate": round(wr, 2),
        "net_pnl": round(net, 2),
        "return_pct": round((net / initial_capital) * 100.0, 2) if initial_capital > 0 else 0.0,
        "profit_factor": round(pf, 2),
        "expectancy": round(exp, 2),
        "max_drawdown_pct": round(max_dd_pct, 2),
        "max_drawdown_usd": round(max_dd_usd, 2),
        "avg_rr": round(avg_rr, 2),
        "sharpe_ratio": sharpe,
    }


async def run_backtest(
    config: Dict[str, Any],
    symbols: List[str],
    timeframe: str = "15m",
    initial_capital: float = 100000.0,
    risk_per_trade_pct: float = 1.0,
    leverage: float = 1.0,
    spread_bps: float = 2.0,
    commission_bps: float = 5.0,
    slippage_bps: float = 1.5,
    limit: int = 400,
    lookback_days: int = 365,
) -> Dict[str, Any]:
    all_trades: List[Dict[str, Any]] = []
    combined_curve: List[Dict[str, Any]] = []
    symbol_breakdown: List[Dict[str, Any]] = []
    oos_trades: List[Dict[str, Any]] = []
    wf_windows: List[Dict[str, Any]] = []

    per_sym_cap = initial_capital / max(len(symbols), 1)
    total_max_dd_pct = 0.0
    total_max_dd_usd = 0.0
    total_bars = 0
    data_sources: List[str] = []
    primary_candles: List[NormalizedCandle] = []
    min_ts: Optional[int] = None
    max_ts: Optional[int] = None

    for sym in symbols:
        htf_rules = config.get("htf_rules") or []
        htf_tf = config.get("higher_timeframe_filter")
        htf_tfs = list({r.get("timeframe") for r in htf_rules if r.get("timeframe")}) if htf_rules else ([htf_tf] if htf_tf else [])
        fetch_tasks = [_get_backtest_candles(sym, timeframe, lookback_days)]
        for tf_i in htf_tfs:
            fetch_tasks.append(_get_backtest_candles(sym, tf_i, lookback_days))
        fetched = await asyncio.gather(*fetch_tasks)
        candles, data_source = fetched[0]
        if not primary_candles and candles:
            primary_candles = candles
        htf_candles: Optional[Any] = None
        if len(htf_tfs) > 1:
            htf_candles = {
                tf_i: fetched[idx + 1][0]
                for idx, tf_i in enumerate(htf_tfs)
            }
        elif len(htf_tfs) == 1:
            htf_candles = fetched[1][0]
        total_bars += len(candles)
        data_sources.append(data_source)
        if candles:
            min_ts = candles[0].time if min_ts is None else min(min_ts, candles[0].time)
            max_ts = candles[-1].time if max_ts is None else max(max_ts, candles[-1].time)
        if len(candles) < 50:
            symbol_breakdown.append({"symbol": sym, "trades": 0, "win_rate": 0.0, "net_pnl": 0.0, "note": "Insufficient candles"})
            continue

        # Full sample run
        sim = _simulate_candles_slice(
            config, sym, candles, per_sym_cap, risk_per_trade_pct, leverage, spread_bps, commission_bps, slippage_bps, htf_candles=htf_candles
        )
        all_trades.extend(sim["trades"])
        combined_curve.extend(sim["equity_curve"])
        total_max_dd_pct = max(total_max_dd_pct, sim["max_dd_pct"])
        total_max_dd_usd += sim["max_dd_usd"]

        sym_wins = sum(1 for t in sim["trades"] if t["net_pnl"] > 0)
        symbol_breakdown.append(
            {
                "symbol": sym,
                "trades": len(sim["trades"]),
                "win_rate": round((sym_wins / len(sim["trades"]) * 100.0), 2) if sim["trades"] else 0.0,
                "net_pnl": sim["net_pnl"],
            }
        )

        # Out-of-Sample (last 30% of candles, strictly unseen)
        split_idx = int(len(candles) * 0.7)
        oos_slice = candles[max(0, split_idx - 30) :]  # warm-up bars for indicator calculation, no future leakage
        oos_htf = _slice_htf_for_window(htf_candles, oos_slice, timeframe, htf_tf) if htf_tf else None
        oos_sim = _simulate_candles_slice(
            config, sym, oos_slice, per_sym_cap, risk_per_trade_pct, leverage, spread_bps, commission_bps, slippage_bps, htf_candles=oos_htf
        )
        oos_trades.extend(oos_sim["trades"])

        # Walk-Forward Optimization across 3 rolling folds (optimize SL/TP on in-sample, evaluate on next OOS fold)
        fold_size = len(candles) // 4
        if fold_size >= 45:
            for f in range(3):
                is_slice = candles[f * fold_size : (f + 2) * fold_size]
                oos_fold = candles[(f + 2) * fold_size - 30 : (f + 3) * fold_size]
                is_htf = _slice_htf_for_window(htf_candles, is_slice, timeframe, htf_tf) if htf_tf else None
                oos_fold_htf = _slice_htf_for_window(htf_candles, oos_fold, timeframe, htf_tf) if htf_tf else None
                best_cfg = dict(config)
                best_is_ret = -1e9
                for sl_cand, tp_cand in [(1.0, 2.0), (1.5, 3.0), (2.0, 4.0)]:
                    cand_cfg = {**config, "sl_pct": sl_cand, "tp_pct": tp_cand}
                    res_is = _simulate_candles_slice(
                        cand_cfg, sym, is_slice, per_sym_cap, risk_per_trade_pct, leverage, spread_bps, commission_bps, slippage_bps, htf_candles=is_htf
                    )
                    if res_is["return_pct"] > best_is_ret:
                        best_is_ret = res_is["return_pct"]
                        best_cfg = cand_cfg

                res_oos = _simulate_candles_slice(
                    best_cfg, sym, oos_fold, per_sym_cap, risk_per_trade_pct, leverage, spread_bps, commission_bps, slippage_bps, htf_candles=oos_fold_htf
                )
                wf_windows.append(
                    {
                        "symbol": sym,
                        "fold": f + 1,
                        "selected_sl": best_cfg.get("sl_pct"),
                        "selected_tp": best_cfg.get("tp_pct"),
                        "in_sample_return_pct": best_is_ret,
                        "out_of_sample_return_pct": res_oos["return_pct"],
                        "oos_trades": len(res_oos["trades"]),
                    }
                )

    all_trades.sort(key=lambda t: t["exit_time"])
    combined_curve.sort(key=lambda p: p["time"])
    metrics = _compute_stats(all_trades, initial_capital, total_max_dd_pct, total_max_dd_usd)
    oos_metrics = _compute_stats(oos_trades, initial_capital, total_max_dd_pct, total_max_dd_usd)

    # Monthly returns breakdown
    monthly_map: Dict[str, float] = defaultdict(float)
    for t in all_trades:
        dt = datetime.fromtimestamp(t["exit_time"], tz=timezone.utc)
        monthly_map[dt.strftime("%Y-%m")] += t["net_pnl"]
    monthly_returns = [{"month": k, "net_pnl": round(v, 2)} for k, v in sorted(monthly_map.items())]

    # Strategy Robustness Score (0 - 100)
    score = 0
    strengths: List[str] = []
    weaknesses: List[str] = []
    warnings: List[str] = [
        "Historical backtests do not guarantee future performance. Always forward-test in paper mode."
    ]

    pf = metrics["profit_factor"]
    if pf >= 1.5:
        score += 25
        strengths.append(f"Healthy Profit Factor ({pf:.2f})")
    elif pf >= 1.1:
        score += 15
    else:
        weaknesses.append(f"Low Profit Factor ({pf:.2f} < 1.10)")

    dd = metrics["max_drawdown_pct"]
    if dd <= 10.0:
        score += 20
        strengths.append(f"Controlled Max Drawdown ({dd:.2f}%)")
    elif dd <= 20.0:
        score += 10
    else:
        weaknesses.append(f"High Max Drawdown ({dd:.2f}%)")

    tc = metrics["total_trades"]
    if tc >= 30:
        score += 20
        strengths.append(f"Statistically meaningful sample ({tc} trades)")
    elif tc >= 10:
        score += 10
        warnings.append(f"Moderate sample size ({tc} trades); aim for 30+ trades to reduce variance.")
    else:
        weaknesses.append(f"Very low trade count ({tc} trades) — high overfitting risk.")
        warnings.append("Insufficient trades for statistical significance.")

    if oos_metrics["net_pnl"] > 0 and oos_metrics["total_trades"] > 0:
        score += 20
        strengths.append(f"Positive Out-of-Sample Return (${oos_metrics['net_pnl']:.2f})")
    else:
        weaknesses.append("Out-of-sample (30% unseen) performance is flat or negative.")
        warnings.append("Potential overfitting: strategy struggled on out-of-sample data.")

    pos_wf = sum(1 for w in wf_windows if w["out_of_sample_return_pct"] > 0)
    if wf_windows and (pos_wf / len(wf_windows)) >= 0.5:
        score += 15
        strengths.append(f"Walk-Forward consistency ({pos_wf}/{len(wf_windows)} OOS folds positive)")
    elif wf_windows:
        weaknesses.append(f"Weak Walk-Forward stability ({pos_wf}/{len(wf_windows)} OOS folds positive)")

    grade = "A" if score >= 80 else "B" if score >= 60 else "C" if score >= 40 else "D"
    actual_days = round((max_ts - min_ts) / 86400.0, 1) if (min_ts and max_ts and max_ts > min_ts) else 0.0
    date_start = datetime.fromtimestamp(min_ts, tz=timezone.utc).strftime("%Y-%m-%d") if min_ts else None
    date_end = datetime.fromtimestamp(max_ts, tz=timezone.utc).strftime("%Y-%m-%d") if max_ts else None
    if actual_days > 0 and actual_days < lookback_days * 0.7:
        warnings.append(
            f"Genuine exchange history for {timeframe} covers {actual_days} days ({date_start} to {date_end}). "
            "Switch timeframe to 1h, 4h, or 1d for full 1-year real historical coverage."
        )

    extended = compute_extended_metrics(all_trades, initial_capital, combined_curve)
    regimes = classify_market_regimes(primary_candles, all_trades)
    monte_carlo = run_monte_carlo(all_trades, initial_capital, simulations=500, seed=42)

    if len(symbols) == 1:
        warnings.append("Single-instrument test: results may not generalize across other markets.")
    if all_trades:
        top_win = max((t["net_pnl"] for t in all_trades), default=0.0)
        if metrics["net_pnl"] > 0 and top_win > metrics["net_pnl"] * 0.6:
            warnings.append("High profit concentration: a single trade accounts for >60% of net profit.")

    data_coverage = {
        "lookback_days": lookback_days,
        "actual_days_covered": actual_days,
        "date_start": date_start,
        "date_end": date_end,
        "bars_analyzed": total_bars,
        "data_source": data_sources[0] if data_sources else "REAL_HISTORICAL",
    }

    return {
        **data_coverage,
        "data_coverage": data_coverage,
        "metrics": {
            **metrics,
            **extended,
            "out_of_sample": oos_metrics,
            "walk_forward": wf_windows,
            "monthly_returns": monthly_returns,
            "symbol_breakdown": symbol_breakdown,
        },
        "robustness": {
            "score": min(100, score),
            "grade": grade,
            "component_weights": {
                "profit_factor": 25,
                "drawdown": 20,
                "sample_size": 20,
                "oos_profitability": 20,
                "walk_forward_consistency": 15,
            },
            "strengths": strengths,
            "weaknesses": weaknesses,
            "warnings": warnings,
        },
        "analytics": {
            "extended": extended,
            "regimes": regimes,
            "monte_carlo": monte_carlo,
        },
        "equity_curve": combined_curve,
        "trades": all_trades,
    }
