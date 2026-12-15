"""Deterministic Risk Engine & Portfolio Risk Intelligence."""
import json
from typing import Any, Dict, Iterable, List, Optional, Tuple
from sqlalchemy.ext.asyncio import AsyncSession

from app.engine.pnl import compute_account_metrics
from app.market_data.base import NormalizedTick
from app.market_data.manager import market_data_manager
from app.models.account import TradingAccount
from app.models.apexpilot import RiskEvent, TradingBot
from app.models.position import Position


CORRELATION_GROUPS = {
    "CRYPTO_MAJORS": {"BTC-USD", "ETH-USD", "SOL-USD", "BNB-USD", "XRP-USD", "ADA-USD", "DOGE-USD", "AVAX-USD", "LINK-USD", "DOT-USD"},
    "INDIAN_INDICES_BANKS": {"NIFTY50", "BANKNIFTY", "SENSEX", "HDFCBANK.NS", "ICICIBANK.NS"},
    "INDIAN_IT": {"TCS.NS", "INFY.NS"},
    "PRECIOUS_METALS": {"GOLD-MCX", "GOLDM-MCX", "SILVER-MCX", "SILVERM-MCX", "MCX-GOLD", "MCX-SILVER"},
    "ENERGY": {"CRUDEOIL-MCX", "NATURALGAS-MCX", "MCX-CRUDE", "MCX-NATGAS"},
    "INDUSTRIAL_METALS": {"COPPER-MCX", "ALUMINIUM-MCX", "MCX-COPPER"},
    "FX_USD": {"EUR-USD", "GBP-USD", "USD-JPY", "USD-INR", "AUD-USD"},
}


def get_symbol_correlation_group(symbol: str) -> str:
    for grp, syms in CORRELATION_GROUPS.items():
        if symbol in syms:
            return grp
    return f"OTHER_{symbol}"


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


def compute_dynamic_position_size(
    equity: float,
    buying_power: float,
    risk_pct: float,
    entry_price: float,
    stop_loss_price: float,
    fx_rate: float = 1.0,
    atr_value: Optional[float] = None,
    precision: int = 4,
) -> Dict[str, Any]:
    """Deterministic volatility-aware position sizing.

    If ATR > 3% of entry price, scales risk down proportionally so high volatility
    regimes cannot oversize positions.
    """
    if equity <= 0 or entry_price <= 0 or fx_rate <= 0:
        return {"qty": 0.0, "effective_risk_pct": 0.0, "volatility_scale": 1.0}

    sl_dist_usd = abs(entry_price - stop_loss_price) * fx_rate
    if sl_dist_usd <= 0:
        return {"qty": 0.0, "effective_risk_pct": 0.0, "volatility_scale": 1.0}

    vol_scale = 1.0
    if atr_value and atr_value > 0:
        atr_pct = (atr_value / entry_price) * 100.0
        if atr_pct > 3.0:
            vol_scale = max(0.25, round(3.0 / atr_pct, 4))

    eff_risk_pct = risk_pct * vol_scale
    risk_usd = equity * (eff_risk_pct / 100.0)
    raw_qty = risk_usd / sl_dist_usd
    max_qty = (max(0.0, buying_power) * 0.5) / (entry_price * fx_rate)
    qty = round(min(raw_qty, max_qty), precision)
    return {
        "qty": max(0.0, qty),
        "effective_risk_pct": round(eff_risk_pct, 4),
        "volatility_scale": vol_scale,
        "risk_usd": round(risk_usd, 2),
    }


async def record_risk_event(
    db: AsyncSession,
    user_id: str,
    event_type: str,
    message: str,
    severity: str = "WARNING",
    account_id: Optional[str] = None,
    bot_id: Optional[str] = None,
    symbol: Optional[str] = None,
    details: Optional[Dict[str, Any]] = None,
) -> RiskEvent:
    ev = RiskEvent(
        user_id=user_id,
        account_id=account_id,
        bot_id=bot_id,
        event_type=event_type,
        severity=severity,
        symbol=symbol,
        message=message,
        details_json=json.dumps(details) if details else None,
    )
    db.add(ev)
    return ev


def compute_portfolio_risk_report(
    account: TradingAccount,
    positions: List[Position],
    bots: List[TradingBot],
    ticks: dict[str, NormalizedTick],
    risk_events: List[RiskEvent],
) -> Dict[str, Any]:
    """Compute portfolio-wide exposure, utilization, concentration, bot risk & alerts."""
    metrics = compute_account_metrics(account, positions, ticks)
    equity = max(float(metrics["equity"]), 1e-6)
    margin_used = float(metrics["margin_used"])
    cap_util_pct = round((margin_used / equity) * 100.0, 2)

    symbol_exposures: List[Dict[str, Any]] = []
    corr_map: Dict[str, Dict[str, Any]] = {}
    total_exposure_usd = 0.0

    for p in positions:
        inst = market_data_manager.get_instrument(p.symbol)
        fx = market_data_manager.get_fx_rate_to_usd(inst.quote_asset if inst else "USD")
        t = ticks.get(p.symbol)
        mark = t.price if t else p.avg_entry_price
        notional_usd = round(p.quantity * mark * fx, 2)
        total_exposure_usd += notional_usd
        grp = get_symbol_correlation_group(p.symbol)
        pct_eq = round((notional_usd / equity) * 100.0, 2)
        symbol_exposures.append(
            {
                "symbol": p.symbol,
                "side": p.side,
                "notional_usd": notional_usd,
                "pct_of_equity": pct_eq,
                "correlation_group": grp,
            }
        )
        if grp not in corr_map:
            corr_map[grp] = {"group": grp, "positions": 0, "notional_usd": 0.0, "pct_of_equity": 0.0}
        corr_map[grp]["positions"] += 1
        corr_map[grp]["notional_usd"] = round(corr_map[grp]["notional_usd"] + notional_usd, 2)
        corr_map[grp]["pct_of_equity"] = round((corr_map[grp]["notional_usd"] / equity) * 100.0, 2)

    gross_leverage = round(total_exposure_usd / equity, 2)
    max_symbol_conc = max((s["pct_of_equity"] for s in symbol_exposures), default=0.0)
    max_corr_conc = max((c["pct_of_equity"] for c in corr_map.values()), default=0.0)

    # Bot-wise contribution & allocation summary
    bot_contrib: List[Dict[str, Any]] = []
    total_bot_alloc = 0.0
    for b in bots:
        rc = json.loads(b.risk_config_json or "{}")
        st = json.loads(b.stats_json or "{}")
        alloc = float(rc.get("capital_allocation") or 100000.0)
        if b.status == "ACTIVE":
            total_bot_alloc += alloc
        bot_contrib.append(
            {
                "bot_id": b.id,
                "name": b.name,
                "status": b.status,
                "timeframe": b.timeframe,
                "capital_allocation": alloc,
                "net_pnl": round(float(st.get("net_pnl", 0.0)), 2),
                "trades_count": int(st.get("trades_count", 0)),
                "halt_reason": b.halt_reason,
            }
        )

    # Deterministic Portfolio Risk Score (0 = safest, 100 = critical)
    dd_ratio = min(1.0, metrics["drawdown_pct"] / max(account.max_drawdown_pct, 1.0))
    dl_ratio = min(1.0, abs(min(0.0, metrics["daily_pnl_pct"])) / max(account.daily_loss_limit_pct, 1.0))
    util_ratio = min(1.0, cap_util_pct / 100.0)
    conc_ratio = min(1.0, max_symbol_conc / 100.0)
    risk_score = round((dd_ratio * 35.0 + dl_ratio * 25.0 + util_ratio * 20.0 + conc_ratio * 20.0), 1)
    if account.is_trading_halted or risk_score >= 75:
        risk_level = "CRITICAL"
    elif risk_score >= 50:
        risk_level = "ELEVATED"
    elif risk_score >= 25:
        risk_level = "MODERATE"
    else:
        risk_level = "LOW"

    alerts: List[Dict[str, str]] = []
    if account.is_trading_halted:
        alerts.append({"severity": "CRITICAL", "message": account.halt_reason or "Account trading is halted."})
    if dd_ratio >= 0.75:
        alerts.append({"severity": "HIGH", "message": f"Drawdown {metrics['drawdown_pct']:.2f}% is nearing limit {account.max_drawdown_pct:.2f}%."})
    if dl_ratio >= 0.75:
        alerts.append({"severity": "HIGH", "message": f"Daily P&L {metrics['daily_pnl_pct']:.2f}% is nearing daily loss limit -{account.daily_loss_limit_pct:.2f}%."})
    if cap_util_pct >= 70.0:
        alerts.append({"severity": "WARNING", "message": f"Capital utilization is elevated at {cap_util_pct:.1f}%."})
    if max_symbol_conc >= 40.0:
        alerts.append({"severity": "WARNING", "message": f"High single-symbol concentration ({max_symbol_conc:.1f}% of equity)."})
    if any(b.status == "HALTED" for b in bots):
        alerts.append({"severity": "HIGH", "message": "One or more bots are HALTED due to risk limits."})

    return {
        "account_id": account.id,
        "account_name": account.name,
        "is_trading_halted": account.is_trading_halted,
        "halt_reason": account.halt_reason,
        "equity": round(equity, 2),
        "balance": round(account.balance, 2),
        "margin_used": round(margin_used, 2),
        "free_margin": round(max(0.0, equity - margin_used), 2),
        "total_exposure_usd": round(total_exposure_usd, 2),
        "capital_utilization_pct": cap_util_pct,
        "gross_leverage": gross_leverage,
        "drawdown_pct": round(metrics["drawdown_pct"], 2),
        "max_drawdown_pct": account.max_drawdown_pct,
        "daily_pnl_pct": round(metrics["daily_pnl_pct"], 2),
        "daily_loss_limit_pct": account.daily_loss_limit_pct,
        "max_symbol_concentration_pct": max_symbol_conc,
        "max_correlation_concentration_pct": max_corr_conc,
        "active_bot_allocated_capital": round(total_bot_alloc, 2),
        "risk_score": risk_score,
        "risk_level": risk_level,
        "alerts": alerts,
        "symbol_exposures": sorted(symbol_exposures, key=lambda x: x["notional_usd"], reverse=True),
        "correlation_groups": sorted(corr_map.values(), key=lambda x: x["notional_usd"], reverse=True),
        "bot_contributions": bot_contrib,
        "risk_events": [
            {
                "id": ev.id,
                "event_type": ev.event_type,
                "severity": ev.severity,
                "symbol": ev.symbol,
                "message": ev.message,
                "created_at": ev.created_at.isoformat() if ev.created_at else None,
            }
            for ev in risk_events
        ],
    }
