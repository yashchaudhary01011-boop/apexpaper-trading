"""ApexPilot Realistic Backtester, Out-of-Sample, Walk-Forward & Robustness Engine.

Strictly causal (zero look-ahead bias): bar `i` signals are evaluated using only
`candles[:i+1]` and filled with spread + slippage + commission.
"""
import math
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from app.apexpilot.rule_engine import evaluate_strategy_on_candles
from app.market_data.base import NormalizedCandle
from app.market_data.manager import market_data_manager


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
                    exit_price = sl * (1.0 - half_spread - slip_mult)
                    close_reason = "SL"
                elif open_pos.get("trail") and bar.low <= open_pos["trail"]:
                    exit_price = open_pos["trail"] * (1.0 - half_spread - slip_mult)
                    close_reason = "TRAILING_STOP"
                elif bar.high >= tp:
                    exit_price = tp * (1.0 - half_spread)
                    close_reason = "TP"
            else:
                if bar.high >= sl:
                    exit_price = sl * (1.0 + half_spread + slip_mult)
                    close_reason = "SL"
                elif open_pos.get("trail") and bar.high >= open_pos["trail"]:
                    exit_price = open_pos["trail"] * (1.0 + half_spread + slip_mult)
                    close_reason = "TRAILING_STOP"
                elif bar.low <= tp:
                    exit_price = tp * (1.0 + half_spread)
                    close_reason = "TP"

            if exit_price is not None:
                gross = (exit_price - entry) * qty if side == "BUY" else (entry - exit_price) * qty
                exit_fee = exit_price * qty * comm_mult
                net_pnl = gross - open_pos["entry_fee"] - exit_fee
                balance += gross - exit_fee
                peak = max(peak, balance)
                dd_usd = max(0.0, peak - balance)
                dd_pct = (dd_usd / peak * 100.0) if peak > 0 else 0.0
                max_dd_usd = max(max_dd_usd, dd_usd)
                max_dd_pct = max(max_dd_pct, dd_pct)

                risk_usd = abs(entry - sl) * qty
                rr = round(net_pnl / risk_usd, 2) if risk_usd > 0 else 0.0
                trades.append(
                    {
                        "symbol": symbol,
                        "side": "LONG" if side == "BUY" else "SHORT",
                        "qty": round(qty, 6),
                        "entry_price": round(entry, 4),
                        "exit_price": round(exit_price, 4),
                        "entry_time": open_pos["entry_time"],
                        "exit_time": bar.time,
                        "net_pnl": round(net_pnl, 2),
                        "r_multiple": rr,
                        "close_reason": close_reason,
                        "reason": open_pos["reason"],
                    }
                )
                equity_curve.append({"time": bar.time, "equity": round(balance, 2)})
                open_pos = None
                continue

        # 2. Evaluate causal entry signal using ONLY `candles[:i+1]`, enter at `next_bar.open`
        if open_pos is None and balance > 10.0:
            sig, _, _, reason = evaluate_strategy_on_candles(config, candles[: i + 1])
            if sig in ("BUY", "SELL"):
                raw_open = next_bar.open
                fill_entry = (
                    raw_open * (1.0 + half_spread + slip_mult)
                    if sig == "BUY"
                    else raw_open * (1.0 - half_spread - slip_mult)
                )
                sl_dist = fill_entry * (sl_pct / 100.0)
                if sl_dist <= 0:
                    continue
                risk_usd = balance * (risk_per_trade_pct / 100.0)
                qty = min((risk_usd / sl_dist), (balance * leverage * 0.9) / fill_entry)
                if qty <= 0:
                    continue
                entry_fee = fill_entry * qty * comm_mult
                balance -= entry_fee
                sl_price = fill_entry * (1.0 - sl_pct / 100.0) if sig == "BUY" else fill_entry * (1.0 + sl_pct / 100.0)
                tp_price = fill_entry * (1.0 + tp_pct / 100.0) if sig == "BUY" else fill_entry * (1.0 - tp_pct / 100.0)
                trail_price = (
                    (fill_entry * (1.0 - trailing_pct / 100.0) if sig == "BUY" else fill_entry * (1.0 + trailing_pct / 100.0))
                    if trailing_pct
                    else None
                )
                open_pos = {
                    "side": sig,
                    "entry": fill_entry,
                    "qty": qty,
                    "sl": sl_price,
                    "tp": tp_price,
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
) -> Dict[str, Any]:
    all_trades: List[Dict[str, Any]] = []
    combined_curve: List[Dict[str, Any]] = []
    symbol_breakdown: List[Dict[str, Any]] = []
    oos_trades: List[Dict[str, Any]] = []
    wf_windows: List[Dict[str, Any]] = []

    per_sym_cap = initial_capital / max(len(symbols), 1)
    total_max_dd_pct = 0.0
    total_max_dd_usd = 0.0

    for sym in symbols:
        candles = await market_data_manager.get_candles(sym, timeframe, limit)
        if len(candles) < 50:
            symbol_breakdown.append({"symbol": sym, "trades": 0, "win_rate": 0.0, "net_pnl": 0.0, "note": "Insufficient candles"})
            continue

        # Full sample run
        sim = _simulate_candles_slice(
            config, sym, candles, per_sym_cap, risk_per_trade_pct, leverage, spread_bps, commission_bps, slippage_bps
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
        oos_sim = _simulate_candles_slice(
            config, sym, oos_slice, per_sym_cap, risk_per_trade_pct, leverage, spread_bps, commission_bps, slippage_bps
        )
        oos_trades.extend(oos_sim["trades"])

        # Walk-Forward Optimization across 3 rolling folds (optimize SL/TP on in-sample, evaluate on next OOS fold)
        fold_size = len(candles) // 4
        if fold_size >= 45:
            for f in range(3):
                is_slice = candles[f * fold_size : (f + 2) * fold_size]
                oos_fold = candles[(f + 2) * fold_size - 30 : (f + 3) * fold_size]
                best_cfg = dict(config)
                best_is_ret = -1e9
                for sl_cand, tp_cand in [(1.0, 2.0), (1.5, 3.0), (2.0, 4.0)]:
                    cand_cfg = {**config, "sl_pct": sl_cand, "tp_pct": tp_cand}
                    res_is = _simulate_candles_slice(
                        cand_cfg, sym, is_slice, per_sym_cap, risk_per_trade_pct, leverage, spread_bps, commission_bps, slippage_bps
                    )
                    if res_is["return_pct"] > best_is_ret:
                        best_is_ret = res_is["return_pct"]
                        best_cfg = cand_cfg

                res_oos = _simulate_candles_slice(
                    best_cfg, sym, oos_fold, per_sym_cap, risk_per_trade_pct, leverage, spread_bps, commission_bps, slippage_bps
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

    return {
        "metrics": {
            **metrics,
            "out_of_sample": oos_metrics,
            "walk_forward": wf_windows,
            "monthly_returns": monthly_returns,
            "symbol_breakdown": symbol_breakdown,
        },
        "robustness": {
            "score": min(100, score),
            "grade": grade,
            "strengths": strengths,
            "weaknesses": weaknesses,
            "warnings": warnings,
        },
        "equity_curve": combined_curve,
        "trades": all_trades,
    }
