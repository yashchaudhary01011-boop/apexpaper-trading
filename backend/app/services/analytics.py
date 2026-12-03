from collections import defaultdict
from typing import List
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
