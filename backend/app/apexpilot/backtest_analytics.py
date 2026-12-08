"""Advanced Backtesting Intelligence: Extended Metrics, Monte Carlo, Sensitivity & Market Regimes."""
import math
import random
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional

from app.apexpilot.indicators import atr_series, ema_series
from app.market_data.base import NormalizedCandle


def compute_extended_metrics(
    trades: List[Dict[str, Any]],
    initial_capital: float,
    equity_curve: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Compute comprehensive profitability, risk, trading stats & periodic returns.

    Guards against division-by-zero and small-sample misleading ratios (returns None when n < 5 or std == 0).
    """
    n = len(trades)
    wins = [t for t in trades if t["net_pnl"] > 0]
    losses = [t for t in trades if t["net_pnl"] <= 0]

    gross_profit = sum(t["net_pnl"] for t in wins)
    gross_loss = abs(sum(t["net_pnl"] for t in losses))
    net_pnl = sum(t["net_pnl"] for t in trades)
    final_equity = initial_capital + net_pnl
    return_pct = (net_pnl / initial_capital * 100.0) if initial_capital > 0 else 0.0
    profit_factor = (gross_profit / gross_loss) if gross_loss > 0 else (99.99 if gross_profit > 0 else 0.0)

    win_rate = (len(wins) / n * 100.0) if n > 0 else 0.0
    avg_win = (gross_profit / len(wins)) if wins else 0.0
    avg_loss = (gross_loss / len(losses)) if losses else 0.0
    expectancy = ((win_rate / 100.0) * avg_win) - ((1.0 - win_rate / 100.0) * avg_loss)

    r_vals = [t["r_multiple"] for t in trades if t.get("r_multiple") is not None]
    avg_r = round(sum(r_vals) / len(r_vals), 2) if r_vals else None

    # Drawdown analytics from equity curve
    peak = initial_capital
    peak_time = equity_curve[0]["time"] if equity_curve else 0
    max_dd_usd = 0.0
    max_dd_pct = 0.0
    max_dd_dur_sec = 0
    dd_samples: List[float] = []
    drawdown_curve: List[Dict[str, Any]] = []

    for pt in equity_curve:
        eq = float(pt.get("equity", initial_capital))
        ts = int(pt.get("time", 0))
        if eq >= peak:
            peak = eq
            peak_time = ts
        dd_usd = max(0.0, peak - eq)
        dd_pct = (dd_usd / peak * 100.0) if peak > 0 else 0.0
        dd_samples.append(dd_pct)
        max_dd_usd = max(max_dd_usd, dd_usd)
        max_dd_pct = max(max_dd_pct, dd_pct)
        if dd_usd > 0 and peak_time > 0 and ts >= peak_time:
            max_dd_dur_sec = max(max_dd_dur_sec, ts - peak_time)
        drawdown_curve.append({"time": ts, "drawdown_pct": round(dd_pct, 2), "drawdown_usd": round(dd_usd, 2)})

    avg_dd_pct = (sum(dd_samples) / len(dd_samples)) if dd_samples else 0.0
    recovery_factor = round(net_pnl / max_dd_usd, 2) if max_dd_usd > 0 else None

    # Per-trade return series for Sharpe / Sortino (guarded for small samples)
    returns = [t["net_pnl"] / initial_capital for t in trades if initial_capital > 0]
    sharpe_ratio: Optional[float] = None
    sortino_ratio: Optional[float] = None
    if len(returns) >= 5:
        mean_r = sum(returns) / len(returns)
        var_r = sum((r - mean_r) ** 2 for r in returns) / (len(returns) - 1)
        std_r = math.sqrt(var_r)
        if std_r > 1e-9:
            sharpe_ratio = round((mean_r / std_r) * math.sqrt(len(returns)), 2)
        downside = [min(0.0, r) for r in returns]
        down_var = sum(d ** 2 for d in downside) / len(returns)
        down_std = math.sqrt(down_var)
        if down_std > 1e-9:
            sortino_ratio = round((mean_r / down_std) * math.sqrt(len(returns)), 2)

    calmar_ratio = round(return_pct / max_dd_pct, 2) if max_dd_pct > 0.01 and n >= 5 else None

    # Consecutive wins / losses & holding duration
    max_cw = 0
    max_cl = 0
    cur_w = 0
    cur_l = 0
    hold_secs: List[int] = []
    for t in trades:
        if t["net_pnl"] > 0:
            cur_w += 1
            cur_l = 0
            max_cw = max(max_cw, cur_w)
        else:
            cur_l += 1
            cur_w = 0
            max_cl = max(max_cl, cur_l)
        if t.get("exit_time") and t.get("entry_time"):
            hold_secs.append(max(0, int(t["exit_time"]) - int(t["entry_time"])))

    avg_hold_sec = int(sum(hold_secs) / len(hold_secs)) if hold_secs else 0

    long_trades = [t for t in trades if t.get("side") == "LONG"]
    short_trades = [t for t in trades if t.get("side") == "SHORT"]

    def _side_summary(sub: List[Dict[str, Any]]) -> Dict[str, Any]:
        if not sub:
            return {"trades": 0, "win_rate": 0.0, "net_pnl": 0.0}
        w = sum(1 for x in sub if x["net_pnl"] > 0)
        return {
            "trades": len(sub),
            "win_rate": round(w / len(sub) * 100.0, 2),
            "net_pnl": round(sum(x["net_pnl"] for x in sub), 2),
        }

    # Weekly & Daily returns
    weekly_map: Dict[str, float] = defaultdict(float)
    daily_map: Dict[str, float] = defaultdict(float)
    for t in trades:
        dt = datetime.fromtimestamp(t["exit_time"], tz=timezone.utc)
        iso_y, iso_w, _ = dt.isocalendar()
        weekly_map[f"{iso_y}-W{iso_w:02d}"] += t["net_pnl"]
        daily_map[dt.strftime("%Y-%m-%d")] += t["net_pnl"]

    # Risk of Ruin (20-unit bankroll approximation; requires >= 30 trades for statistical reliability)
    risk_of_ruin_pct: Optional[float] = None
    if n >= 30:
        p = win_rate / 100.0
        q = 1.0 - p
        if p <= 0.0:
            risk_of_ruin_pct = 100.0
        elif avg_loss > 0 and avg_win > 0:
            payoff = avg_win / avg_loss
            # Expected edge per unit risked, normalized to [-1, 1]
            edge = (p * payoff - q) / max(payoff, 1.0)
            if edge <= 0:
                risk_of_ruin_pct = 100.0
            else:
                ratio = max(0.0, min(1.0, (1.0 - edge) / (1.0 + edge)))
                risk_of_ruin_pct = round(min(100.0, (ratio ** 20) * 100.0), 2)

    return {
        "initial_capital": round(initial_capital, 2),
        "final_equity": round(final_equity, 2),
        "net_pnl": round(net_pnl, 2),
        "return_pct": round(return_pct, 2),
        "gross_profit": round(gross_profit, 2),
        "gross_loss": round(gross_loss, 2),
        "profit_factor": round(profit_factor, 2),
        "total_trades": n,
        "winning_trades": len(wins),
        "losing_trades": len(losses),
        "win_rate": round(win_rate, 2),
        "average_win": round(avg_win, 2),
        "average_loss": round(avg_loss, 2),
        "largest_win": round(max((t["net_pnl"] for t in trades), default=0.0), 2),
        "largest_loss": round(min((t["net_pnl"] for t in trades), default=0.0), 2),
        "expectancy": round(expectancy, 2),
        "average_r": avg_r,
        "max_drawdown": round(max_dd_usd, 2),
        "max_drawdown_pct": round(max_dd_pct, 2),
        "max_drawdown_duration_sec": max_dd_dur_sec,
        "average_drawdown_pct": round(avg_dd_pct, 2),
        "recovery_factor": recovery_factor,
        "sharpe_ratio": sharpe_ratio,
        "sortino_ratio": sortino_ratio,
        "calmar_ratio": calmar_ratio,
        "risk_of_ruin_pct": risk_of_ruin_pct,
        "max_consecutive_wins": max_cw,
        "max_consecutive_losses": max_cl,
        "avg_holding_sec": avg_hold_sec,
        "long_stats": _side_summary(long_trades),
        "short_stats": _side_summary(short_trades),
        "drawdown_curve": drawdown_curve,
        "weekly_returns": [{"week": k, "net_pnl": round(v, 2)} for k, v in sorted(weekly_map.items())],
        "daily_returns": [{"day": k, "net_pnl": round(v, 2)} for k, v in sorted(daily_map.items())],
    }


def run_monte_carlo(
    trades: List[Dict[str, Any]],
    initial_capital: float,
    simulations: int = 500,
    seed: int = 42,
    ruin_drawdown_pct: float = 25.0,
    method: str = "bootstrap",
) -> Dict[str, Any]:
    """Reproducible Monte Carlo simulation on actual completed backtest trades."""
    simulations = max(50, min(2000, int(simulations)))
    if not trades:
        return {
            "simulations": simulations,
            "seed": seed,
            "method": method,
            "sample_trades": 0,
            "error": "No completed trades available for Monte Carlo simulation.",
        }

    pnls = [float(t["net_pnl"]) for t in trades]
    rng = random.Random(seed)
    final_equities: List[float] = []
    max_dds: List[float] = []
    breach_count = 0
    loss_count = 0
    sample_paths: List[List[float]] = []

    for s_idx in range(simulations):
        if method == "reshuffle":
            seq = list(pnls)
            rng.shuffle(seq)
        else:
            seq = [rng.choice(pnls) for _ in range(len(pnls))]

        eq = initial_capital
        peak = eq
        max_dd = 0.0
        path = [round(eq, 2)]
        for p in seq:
            eq += p
            if eq > peak:
                peak = eq
            dd = ((peak - eq) / peak * 100.0) if peak > 0 else 0.0
            if dd > max_dd:
                max_dd = dd
            path.append(round(eq, 2))

        final_equities.append(eq)
        max_dds.append(max_dd)
        if eq < initial_capital:
            loss_count += 1
        if max_dd >= ruin_drawdown_pct:
            breach_count += 1
        if s_idx < 10:
            sample_paths.append(path)

    final_equities.sort()
    max_dds.sort()

    def _pct(arr: List[float], q: float) -> float:
        idx = min(len(arr) - 1, max(0, int(round((len(arr) - 1) * q))))
        return round(arr[idx], 2)

    return {
        "simulations": simulations,
        "seed": seed,
        "method": method,
        "sample_trades": len(pnls),
        "ruin_drawdown_pct": ruin_drawdown_pct,
        "equity_percentiles": {
            "p5": _pct(final_equities, 0.05),
            "p25": _pct(final_equities, 0.25),
            "p50": _pct(final_equities, 0.50),
            "p75": _pct(final_equities, 0.75),
            "p95": _pct(final_equities, 0.95),
        },
        "drawdown_percentiles": {
            "p50": _pct(max_dds, 0.50),
            "p95": _pct(max_dds, 0.95),
            "max": round(max_dds[-1], 2),
        },
        "probability_of_loss_pct": round(loss_count / simulations * 100.0, 2),
        "probability_of_breach_pct": round(breach_count / simulations * 100.0, 2),
        "sample_paths": sample_paths,
        "disclaimer": "Monte Carlo reshuffles/bootstraps historical trades and does not predict future returns.",
    }


def classify_market_regimes(
    candles: List[NormalizedCandle],
    trades: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Deterministic regime classification (TRENDING, RANGING, HIGH_VOLATILITY, LOW_VOLATILITY)."""
    if len(candles) < 30 or not trades:
        return {"regimes": [], "note": "Insufficient candles or trades for regime breakdown."}

    closes = [c.close for c in candles]
    ema20 = ema_series(closes, 20)
    atr14 = atr_series(candles, 14)

    valid_atrs = [
        (atr14[i] / closes[i]) for i in range(len(candles)) if atr14[i] is not None and closes[i] > 0
    ]
    med_atr_pct = sorted(valid_atrs)[len(valid_atrs) // 2] if valid_atrs else 0.01

    bar_regime: Dict[int, str] = {}
    for i in range(20, len(candles)):
        e_now = ema20[i]
        e_prev = ema20[i - 5]
        a_now = atr14[i]
        px = closes[i]
        if e_now is None or e_prev is None or a_now is None or px <= 0:
            bar_regime[candles[i].time] = "RANGING"
            continue
        slope_pct = abs(e_now - e_prev) / px * 100.0
        atr_pct = a_now / px
        if atr_pct > med_atr_pct * 1.4:
            bar_regime[candles[i].time] = "HIGH_VOLATILITY"
        elif slope_pct >= 0.4:
            bar_regime[candles[i].time] = "TRENDING"
        elif atr_pct < med_atr_pct * 0.7:
            bar_regime[candles[i].time] = "LOW_VOLATILITY"
        else:
            bar_regime[candles[i].time] = "RANGING"

    groups: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for t in trades:
        reg = bar_regime.get(t["entry_time"], "RANGING")
        groups[reg].append(t)

    out = []
    for reg, grp in groups.items():
        wins = [x for x in grp if x["net_pnl"] > 0]
        losses = [x for x in grp if x["net_pnl"] <= 0]
        gp = sum(x["net_pnl"] for x in wins)
        gl = abs(sum(x["net_pnl"] for x in losses))
        pf = round(gp / gl, 2) if gl > 0 else (99.99 if gp > 0 else 0.0)
        out.append({
            "regime": reg,
            "trades": len(grp),
            "win_rate": round(len(wins) / len(grp) * 100.0, 2),
            "profit_factor": pf,
            "net_pnl": round(sum(x["net_pnl"] for x in grp), 2),
            "long_pnl": round(sum(x["net_pnl"] for x in grp if x.get("side") == "LONG"), 2),
            "short_pnl": round(sum(x["net_pnl"] for x in grp if x.get("side") == "SHORT"), 2),
        })

    return {
        "regimes": sorted(out, key=lambda r: r["net_pnl"], reverse=True),
        "definition": "Deterministic EMA-20 5-bar slope (>=0.4% = TRENDING) and ATR-14/close vs median (>1.4x = HIGH_VOLATILITY, <0.7x = LOW_VOLATILITY).",
    }


def run_parameter_sensitivity(
    simulate_fn: Callable[[Dict[str, Any], List[NormalizedCandle]], Dict[str, Any]],
    base_config: Dict[str, Any],
    candles: List[NormalizedCandle],
    sl_values: List[float],
    tp_values: List[float],
    max_combinations: int = 25,
) -> Dict[str, Any]:
    """Controlled parameter grid search with max-combination safeguard and OOS check."""
    combos = [(round(s, 3), round(t, 3)) for s in sl_values for t in tp_values]
    if len(combos) > max_combinations:
        return {
            "error": f"Requested {len(combos)} combinations exceeds safeguard limit ({max_combinations}).",
            "cells": [],
        }
    split_idx = int(len(candles) * 0.7)
    is_candles = candles[:split_idx]
    oos_candles = candles[max(0, split_idx - 30) :]

    cells = []
    for sl_v, tp_v in combos:
        cand_cfg = {**base_config, "sl_pct": sl_v, "tp_pct": tp_v, "sl_type": "PERCENT"}
        is_sim = simulate_fn(cand_cfg, is_candles)
        oos_sim = simulate_fn(cand_cfg, oos_candles)
        is_trades = is_sim["trades"]
        wins = [x for x in is_trades if x["net_pnl"] > 0]
        losses = [x for x in is_trades if x["net_pnl"] <= 0]
        gp = sum(x["net_pnl"] for x in wins)
        gl = abs(sum(x["net_pnl"] for x in losses))
        pf = round(gp / gl, 2) if gl > 0 else (99.99 if gp > 0 else 0.0)
        cells.append({
            "sl_pct": sl_v,
            "tp_pct": tp_v,
            "trades": len(is_trades),
            "in_sample_return_pct": is_sim["return_pct"],
            "oos_return_pct": oos_sim["return_pct"],
            "profit_factor": pf,
            "max_dd_pct": is_sim["max_dd_pct"],
        })

    warnings: List[str] = []
    if cells:
        best = max(cells, key=lambda c: c["in_sample_return_pct"])
        if best["trades"] < 10:
            warnings.append("Best parameter combination has < 10 trades (high overfitting risk).")
        if best["in_sample_return_pct"] > 0 and best["oos_return_pct"] <= 0:
            warnings.append("Best in-sample parameters collapsed out-of-sample (<= 0%).")
        pos_count = sum(1 for c in cells if c["in_sample_return_pct"] > 0)
        if pos_count == 1 and len(cells) >= 4:
            warnings.append("Only 1 narrow parameter cell was profitable — fragile optimum.")

    return {
        "cells": cells,
        "warnings": warnings,
        "auto_deployed": False,
    }
