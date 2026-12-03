from typing import Iterable, Optional, Tuple
from app.models.account import TradingAccount
from app.models.position import Position
from app.market_data.base import NormalizedTick
from app.engine.pnl import compute_account_metrics


def evaluate_account_risk(
    account: TradingAccount,
    positions: Iterable[Position],
    ticks: dict[str, NormalizedTick],
) -> Tuple[bool, Optional[str]]:
    """Check daily loss limit & max drawdown rules.

    Returns (should_halt, reason).
    """
    if account.is_trading_halted:
        return True, account.halt_reason or "Account trading is halted."

    metrics = compute_account_metrics(account, positions, ticks)
    if metrics["drawdown_pct"] >= account.max_drawdown_pct:
        return (
            True,
            f"Max drawdown limit reached ({metrics['drawdown_pct']:.2f}% >= {account.max_drawdown_pct:.2f}%).",
        )

    if metrics["daily_pnl_pct"] <= -abs(account.daily_loss_limit_pct):
        return (
            True,
            f"Daily loss limit reached ({metrics['daily_pnl_pct']:.2f}% <= -{account.daily_loss_limit_pct:.2f}%).",
        )

    return False, None
