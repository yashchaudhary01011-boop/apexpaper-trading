from collections import defaultdict
from typing import Any, List
from app.models.account import TradingAccount
from app.models.trade import Trade
from app.schemas.trade import AnalyticsSummary, BreakdownItem, EquityPoint


def compute_analytics(account: TradingAccount, trades: List[Trade]) -> AnalyticsSummary:
    ordered = sorted(trades, key=lambda t: t.closed_at)
    total = len(ordered)

    wins = [t for t in ordered if t.net_pnl > 0]
    losses = [t for t in ordered if t.net_pnl <= 0]

    gross_profit = sum(t.net_pnl for t in wins)
    gross_loss = abs(sum(t.net_pnl for t in losses))
    net_pnl = sum(t.net_pnl for t in ordered)
    total_fees = sum(t.fees for t in ordered)

    win_rate = (len(wins) / total * 100.0) if total > 0 else 0.0
    avg_win = (gross_profit / len(wins)) if wins else 0.0
    avg_loss = (gross_loss / len(losses)) if losses else 0.0
    profit_factor = (gross_profit / gross_loss) if gross_loss > 0 else (99.99 if gross_profit > 0 else 0.0)

    loss_rate = 1.0 - (win_rate / 100.0)
    expectancy = ((win_rate / 100.0) * avg_win) - (loss_rate * avg_loss)

    r_vals = [t.r_multiple for t in ordered if t.r_multiple is not None]
    avg_r = round(sum(r_vals) / len(r_vals), 2) if r_vals else None

    equity = account.initial_balance
    peak = equity
    max_dd_usd = 0.0
    max_dd_pct = 0.0
    equity_curve: List[EquityPoint] = [
        EquityPoint(
            timestamp=account.created_at.isoformat(),
            equity=round(equity, 2),
            pnl=0.0,
            drawdown_pct=0.0,
        )
    ]

    for t in ordered:
        equity += t.net_pnl
        if equity > peak:
            peak = equity
        dd_usd = max(0.0, peak - equity)
        dd_pct = (dd_usd / peak * 100.0) if peak > 0 else 0.0
        max_dd_usd = max(max_dd_usd, dd_usd)
        max_dd_pct = max(max_dd_pct, dd_pct)
        equity_curve.append(
            EquityPoint(
                timestamp=t.closed_at.isoformat(),
                equity=round(equity, 2),
                pnl=round(t.net_pnl, 2),
                drawdown_pct=round(dd_pct, 2),
            )
        )

    def build_breakdown(key_fn) -> List[BreakdownItem]:
        groups = defaultdict(list)
        for t in ordered:
            groups[key_fn(t)].append(t)
        items: List[BreakdownItem] = []
        for k, grp in groups.items():
            w = sum(1 for x in grp if x.net_pnl > 0)
            items.append(
                BreakdownItem(
                    key=k,
                    trades=len(grp),
                    wins=w,
                    win_rate=round(w / len(grp) * 100.0, 2),
                    net_pnl=round(sum(x.net_pnl for x in grp), 2),
                )
            )
        return sorted(items, key=lambda x: x.net_pnl, reverse=True)

    return AnalyticsSummary(
        total_trades=total,
        winning_trades=len(wins),
        losing_trades=len(losses),
        win_rate=round(win_rate, 2),
        gross_profit=round(gross_profit, 2),
        gross_loss=round(gross_loss, 2),
        net_pnl=round(net_pnl, 2),
        total_fees=round(total_fees, 2),
        profit_factor=round(profit_factor, 2),
        expectancy=round(expectancy, 2),
        average_win=round(avg_win, 2),
        average_loss=round(avg_loss, 2),
        average_r=avg_r,
        max_drawdown_pct=round(max_dd_pct, 2),
        max_drawdown_usd=round(max_dd_usd, 2),
        best_trade_pnl=round(max((t.net_pnl for t in ordered), default=0.0), 2),
        worst_trade_pnl=round(min((t.net_pnl for t in ordered), default=0.0), 2),
        equity_curve=equity_curve,
        by_symbol=build_breakdown(lambda t: t.symbol),
        by_strategy=build_breakdown(lambda t: t.strategy_tag or "Untagged"),
        by_side=build_breakdown(lambda t: t.side),
    )


def _ensure_utc(dt):
    from datetime import timezone
    if dt is None:
        return None
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def compute_advanced_analytics(
    account: TradingAccount,
    trades: List[Trade],
    bots: list | None = None,
    backtests: list | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    symbol_filter: str | None = None,
    strategy_filter: str | None = None,
) -> dict:
    """Part 10 Advanced Performance Intelligence over real stored trades, bots & backtests."""
    import json
    import math
    from datetime import datetime, timezone

    bots = bots or []
    backtests = backtests or []

    start_dt = None
    end_dt = None
    if start_date:
        start_dt = datetime.fromisoformat(start_date).replace(tzinfo=timezone.utc)
    if end_date:
        end_dt = datetime.fromisoformat(end_date).replace(hour=23, minute=59, second=59, tzinfo=timezone.utc)

    filtered: List[Trade] = []
    for t in sorted(trades, key=lambda x: x.closed_at):
        cdt = _ensure_utc(t.closed_at)
        if start_dt and cdt and cdt < start_dt:
            continue
        if end_dt and cdt and cdt > end_dt:
            continue
        if symbol_filter and t.symbol.upper() != symbol_filter.upper():
            continue
        if strategy_filter and (t.strategy_tag or "Untagged") != strategy_filter:
            continue
        filtered.append(t)

    base = compute_analytics(account, filtered)
    total = len(filtered)

    gross_pnl_total = round(sum(t.gross_pnl for t in filtered), 2)
    total_fees = round(sum(t.fees for t in filtered), 2)
    net_pnl_total = round(sum(t.net_pnl for t in filtered), 2)
    fee_drag_pct = round((total_fees / abs(gross_pnl_total) * 100.0), 2) if gross_pnl_total != 0 else 0.0

    # Holding duration (minutes)
    durations = []
    for t in filtered:
        odt = _ensure_utc(t.opened_at)
        cdt = _ensure_utc(t.closed_at)
        if odt and cdt:
            durations.append(max(0.0, (cdt - odt).total_seconds() / 60.0))
    avg_hold_min = round(sum(durations) / len(durations), 2) if durations else None
    max_hold_min = round(max(durations), 2) if durations else None

    # Sharpe & Sortino (small sample guard: n < 5 -> None)
    sharpe = None
    sortino = None
    if total >= 5 and account.initial_balance > 0:
        rets = [t.net_pnl / account.initial_balance for t in filtered]
        mean_r = sum(rets) / len(rets)
        var = sum((r - mean_r) ** 2 for r in rets) / (len(rets) - 1)
        std = math.sqrt(var)
        downside = [min(0.0, r) for r in rets]
        d_var = sum(d ** 2 for d in downside) / len(rets)
        d_std = math.sqrt(d_var)
        ann = math.sqrt(252.0)
        if std > 0:
            sharpe = round((mean_r / std) * ann, 2)
        if d_std > 0:
            sortino = round((mean_r / d_std) * ann, 2)

    # Daily, Weekly, Monthly P&L (UTC)
    daily_map = defaultdict(lambda: {"trades": 0, "wins": 0, "net_pnl": 0.0})
    weekly_map = defaultdict(lambda: {"trades": 0, "wins": 0, "net_pnl": 0.0})
    monthly_map = defaultdict(lambda: {"trades": 0, "wins": 0, "net_pnl": 0.0})
    for t in filtered:
        cdt = _ensure_utc(t.closed_at)
        if not cdt:
            continue
        d_key = cdt.strftime("%Y-%m-%d")
        iso = cdt.isocalendar()
        w_key = f"{iso.year}-W{iso.week:02d}"
        m_key = cdt.strftime("%Y-%m")
        for mp, key in ((daily_map, d_key), (weekly_map, w_key), (monthly_map, m_key)):
            mp[key]["trades"] += 1
            if t.net_pnl > 0:
                mp[key]["wins"] += 1
            mp[key]["net_pnl"] = round(mp[key]["net_pnl"] + t.net_pnl, 2)

    # Consecutive losses & overtrading diagnostics
    max_consec_losses = 0
    cur_consec = 0
    for t in filtered:
        if t.net_pnl <= 0:
            cur_consec += 1
            max_consec_losses = max(max_consec_losses, cur_consec)
        else:
            cur_consec = 0

    overtrading_days = [
        {"date": k, "trades": v["trades"], "net_pnl": v["net_pnl"]}
        for k, v in daily_map.items()
        if v["trades"] >= 8 and v["net_pnl"] < 0
    ]

    # Strategy ranking
    strat_groups = defaultdict(list)
    for t in filtered:
        strat_groups[t.strategy_tag or "Untagged"].append(t)
    strategy_ranking = []
    for s_name, grp in strat_groups.items():
        w_sum = sum(x.net_pnl for x in grp if x.net_pnl > 0)
        l_sum = abs(sum(x.net_pnl for x in grp if x.net_pnl <= 0))
        pf = round(w_sum / l_sum, 2) if l_sum > 0 else (99.99 if w_sum > 0 else 0.0)
        wins_c = sum(1 for x in grp if x.net_pnl > 0)
        strategy_ranking.append(
            {
                "strategy": s_name,
                "trades": len(grp),
                "win_rate": round(wins_c / len(grp) * 100.0, 2),
                "profit_factor": pf,
                "net_pnl": round(sum(x.net_pnl for x in grp), 2),
                "fees": round(sum(x.fees for x in grp), 2),
            }
        )
    strategy_ranking.sort(key=lambda x: x["net_pnl"], reverse=True)

    # Bot-wise performance
    bot_perf = []
    for b in bots:
        st = json.loads(b.stats_json or "{}")
        bot_perf.append(
            {
                "bot_id": b.id,
                "name": b.name,
                "status": b.status,
                "timeframe": b.timeframe,
                "trades_count": int(st.get("trades_count", 0)),
                "net_pnl": round(float(st.get("net_pnl", 0.0)), 2),
            }
        )

    # Backtest benchmark comparison (latest completed runs)
    benchmarks = []
    for bt in backtests[:6]:
        if getattr(bt, "status", "COMPLETED") != "COMPLETED":
            continue
        m = json.loads(bt.metrics_json or "{}")
        benchmarks.append(
            {
                "backtest_id": bt.id,
                "symbols": json.loads(bt.symbols_json or "[]"),
                "timeframe": bt.timeframe,
                "version": bt.strategy_version,
                "net_pnl": m.get("net_pnl", 0.0),
                "win_rate": m.get("win_rate", 0.0),
                "profit_factor": m.get("profit_factor", 0.0),
                "max_drawdown_pct": m.get("max_drawdown_pct", 0.0),
            }
        )

    # Evidence-based insights (strictly from real observed data)
    insights = []
    if total < 10:
        insights.append(
            {
                "type": "SAMPLE_SIZE",
                "message": f"Only {total} closed trade(s) in selected window (< 10 minimum). Collect more paper trades before drawing statistical conclusions.",
            }
        )
    else:
        worst_sym = min(base.by_symbol, key=lambda x: x.net_pnl, default=None)
        if worst_sym and worst_sym.net_pnl < 0:
            insights.append(
                {
                    "type": "WEAK_SYMBOL",
                    "message": f"{worst_sym.key} is your weakest instrument (${worst_sym.net_pnl} across {worst_sym.trades} trades, {worst_sym.win_rate}% WR).",
                }
            )
        if overtrading_days:
            insights.append(
                {
                    "type": "OVERTRADING",
                    "message": f"Detected {len(overtrading_days)} high-frequency losing day(s) (>= 8 trades/day with negative net P&L).",
                }
            )
        if max_consec_losses >= 4:
            insights.append(
                {
                    "type": "DRAWDOWN_CLUSTER",
                    "message": f"Observed a losing streak of {max_consec_losses} consecutive trades; verify cooldown and stop-loss sizing.",
                }
            )
        if fee_drag_pct > 15.0:
            insights.append(
                {
                    "type": "FEE_DRAG",
                    "message": f"Fees (${total_fees}) represent {fee_drag_pct}% of gross P&L; consider higher timeframes or wider targets.",
                }
            )
        if not insights:
            insights.append(
                {
                    "type": "HEALTHY",
                    "message": f"Across {total} trades, expectancy is ${base.expectancy:.2f}/trade with {base.profit_factor:.2f} profit factor.",
                }
            )

    return {
        "summary": base.model_dump(),
        "sharpe_ratio": sharpe,
        "sortino_ratio": sortino,
        "gross_pnl_total": gross_pnl_total,
        "total_fees": total_fees,
        "net_pnl_total": net_pnl_total,
        "fee_drag_pct": fee_drag_pct,
        "avg_holding_minutes": avg_hold_min,
        "max_holding_minutes": max_hold_min,
        "max_consecutive_losses": max_consec_losses,
        "overtrading_days": overtrading_days,
        "daily_pnl": [{"period": k, **v} for k, v in sorted(daily_map.items())],
        "weekly_pnl": [{"period": k, **v} for k, v in sorted(weekly_map.items())],
        "monthly_pnl": [{"period": k, **v} for k, v in sorted(monthly_map.items())],
        "strategy_ranking": strategy_ranking,
        "bot_performance": bot_perf,
        "backtest_benchmarks": benchmarks,
        "insights": insights,
        "slippage_note": "Trade ledger records net P&L after entry/exit fees; execution slippage is tracked per Order/Fill.",
    }


def sanitize_csv_cell(val: Any) -> Any:
    """Neutralize spreadsheet formula injection while preserving numeric values."""
    if val is None or isinstance(val, (int, float)):
        return val
    s = str(val)
    if s and s[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + s
    return s


def export_analytics_csv(trades: List[Trade]) -> str:
    import csv
    import io

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "trade_id",
            "symbol",
            "side",
            "quantity",
            "entry_price",
            "exit_price",
            "gross_pnl",
            "fees",
            "net_pnl",
            "r_multiple",
            "holding_minutes",
            "strategy_tag",
            "close_reason",
            "opened_at_utc",
            "closed_at_utc",
        ]
    )
    for t in sorted(trades, key=lambda x: x.closed_at):
        odt = _ensure_utc(t.opened_at)
        cdt = _ensure_utc(t.closed_at)
        hold_min = round(max(0.0, (cdt - odt).total_seconds() / 60.0), 2) if (odt and cdt) else 0.0
        writer.writerow(
            [
                sanitize_csv_cell(t.id),
                sanitize_csv_cell(t.symbol),
                sanitize_csv_cell(t.side),
                t.quantity,
                t.entry_price,
                t.exit_price,
                t.gross_pnl,
                t.fees,
                t.net_pnl,
                t.r_multiple if t.r_multiple is not None else "",
                hold_min,
                sanitize_csv_cell(t.strategy_tag or ""),
                sanitize_csv_cell(t.close_reason),
                odt.isoformat() if odt else "",
                cdt.isoformat() if cdt else "",
            ]
        )
    return buf.getvalue()
