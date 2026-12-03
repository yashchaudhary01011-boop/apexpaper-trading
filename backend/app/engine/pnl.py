from typing import Iterable, Optional, Tuple
from app.models.account import TradingAccount
from app.models.position import Position
from app.market_data.base import NormalizedTick
from app.market_data.manager import market_data_manager


def compute_position_metrics(
    position: Position, maintenance_margin_pct: float = 5.0
) -> Tuple[float, float, Optional[float]]:
    """Compute position metrics (compatibility wrapper)."""
    tick = market_data_manager.get_latest_tick(position.symbol)
    mark = tick.price if tick else position.avg_entry_price
    return compute_position_metrics_at(position, mark, maintenance_margin_pct)


def compute_position_metrics_at(
    position: Position, mark_price: float, maintenance_margin_pct: float = 5.0
) -> Tuple[float, float, Optional[float]]:
    """Return (unrealized_pnl_usd, unrealized_pnl_pct, liquidation_price)."""
    inst = market_data_manager.get_instrument(position.symbol)
    fx = market_data_manager.get_fx_rate_to_usd(inst.quote_asset if inst else "USD")

    if position.side == "LONG":
        upnl = (mark_price - position.avg_entry_price) * position.quantity * fx
        liq_price = position.avg_entry_price * (
            1.0 - (1.0 / max(position.leverage, 1.0)) + (maintenance_margin_pct / 100.0)
        )
        liq_price = max(0.0, liq_price)
    else:
        upnl = (position.avg_entry_price - mark_price) * position.quantity * fx
        liq_price = position.avg_entry_price * (
            1.0 + (1.0 / max(position.leverage, 1.0)) - (maintenance_margin_pct / 100.0)
        )

    upnl_pct = (upnl / position.margin_used * 100.0) if position.margin_used > 0 else 0.0
    return round(upnl, 4), round(upnl_pct, 2), round(liq_price, 6)


def compute_account_metrics(
    account: TradingAccount,
    positions: Iterable[Position],
    ticks: dict[str, NormalizedTick],
) -> dict:
    unrealized_pnl = 0.0
    margin_used = 0.0
    for pos in positions:
        tick = ticks.get(pos.symbol)
        mark = tick.price if tick else pos.avg_entry_price
        upnl, _, _ = compute_position_metrics_at(pos, mark)
        unrealized_pnl += upnl
        margin_used += pos.margin_used

    equity = account.balance + unrealized_pnl
    buying_power = max(0.0, (equity - margin_used) * account.default_leverage)
    peak_equity = max(account.peak_equity, equity)
    drawdown_pct = ((peak_equity - equity) / peak_equity * 100.0) if peak_equity > 0 else 0.0
    daily_pnl = equity - account.daily_start_equity
    daily_pnl_pct = (
        (daily_pnl / account.daily_start_equity * 100.0) if account.daily_start_equity > 0 else 0.0
    )

    return {
        "equity": round(equity, 2),
        "unrealized_pnl": round(unrealized_pnl, 2),
        "margin_used": round(margin_used, 2),
        "buying_power": round(buying_power, 2),
        "peak_equity": round(peak_equity, 2),
        "drawdown_pct": round(max(0.0, drawdown_pct), 2),
        "daily_pnl": round(daily_pnl, 2),
        "daily_pnl_pct": round(daily_pnl_pct, 2),
    }
