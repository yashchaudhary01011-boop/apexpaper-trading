"""ApexPilot Automated Paper Trading Bot Runner & Correlation Guard.

Integrates directly with MarketDataManager, ExecutionEngine, and WebSocketBroadcaster.
Never duplicates the execution engine.
"""
import asyncio
import json
import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import AsyncSessionLocal
from app.engine.execution import execution_engine
from app.engine.pnl import compute_account_metrics
from app.engine.risk import compute_dynamic_position_size, record_risk_event
from app.market_data.manager import market_data_manager
from app.models.account import TradingAccount
from app.models.apexpilot import BotNotification, BotSignal, Strategy, StrategyVersion, TradingBot
from app.models.position import Position
from app.schemas.order import OrderCreate
from app.services.ws_broadcaster import ws_broadcaster

logger = logging.getLogger(__name__)

CORRELATION_GROUPS = {
    "CRYPTO_MAJORS": {"BTC-USD", "ETH-USD", "SOL-USD", "BNB-USD", "XRP-USD", "ADA-USD", "DOGE-USD", "AVAX-USD", "LINK-USD", "DOT-USD"},
    "INDIAN_INDICES_BANKS": {"NIFTY50", "BANKNIFTY", "SENSEX", "HDFCBANK.NS", "ICICIBANK.NS"},
    "INDIAN_IT": {"TCS.NS", "INFY.NS"},
    "PRECIOUS_METALS": {"GOLD-MCX", "GOLDM-MCX", "SILVER-MCX", "SILVERM-MCX", "MCX-GOLD", "MCX-SILVER"},
    "ENERGY": {"CRUDEOIL-MCX", "NATURALGAS-MCX", "MCX-CRUDE", "MCX-NATGAS"},
    "INDUSTRIAL_METALS": {"COPPER-MCX", "ALUMINIUM-MCX", "MCX-COPPER"},
    "FX_USD": {"EUR-USD", "GBP-USD", "USD-JPY", "USD-INR", "AUD-USD"},
}

DEFAULT_RISK_CONFIG = {
    "capital_allocation": 100000.0,
    "risk_per_trade_pct": 1.0,
    "max_daily_loss_pct": 4.0,
    "max_drawdown_pct": 15.0,
    "max_open_positions": 5,
    "max_daily_trades": 20,
    "max_simultaneous_pairs": 5,
    "max_spread_bps": 35.0,
    "max_leverage": 5.0,
    "cooldown_after_losses": 3,
    "cooldown_minutes": 30,
    "max_correlated_positions": 2,
}


def get_correlation_group(symbol: str) -> str:
    for grp, syms in CORRELATION_GROUPS.items():
        if symbol in syms:
            return grp
    return f"OTHER_{symbol}"


def check_pair_compatibility(symbol: str, timeframe: str) -> Dict[str, Any]:
    inst = market_data_manager.get_instrument(symbol)
    if not inst:
        return {
            "symbol": symbol,
            "compatible": False,
            "reason": "Instrument not found in ApexPaper symbol registry.",
        }
    tick = market_data_manager.get_latest_tick(inst.symbol)
    if not tick:
        return {
            "symbol": inst.symbol,
            "name": inst.name,
            "exchange": inst.exchange,
            "asset_class": inst.asset_class,
            "compatible": False,
            "feed_status": "DISCONNECTED",
            "reason": "No market tick available yet.",
        }
    is_fresh, age_ms = market_data_manager.is_data_fresh(inst.symbol)
    spread_bps = ((tick.ask - tick.bid) / tick.price * 10000.0) if tick.price > 0 else 0.0
    if tick.feed_status in ("DISCONNECTED", "STALE") or not is_fresh:
        return {
            "symbol": inst.symbol,
            "name": inst.name,
            "exchange": inst.exchange,
            "asset_class": inst.asset_class,
            "compatible": False,
            "feed_status": tick.feed_status,
            "spread_bps": round(spread_bps, 2),
            "lot_size": inst.lot_size,
            "tick_size": inst.tick_size,
            "market_hours": inst.market_hours,
            "reason": f"Feed is {tick.feed_status} (age={age_ms}ms).",
        }
    return {
        "symbol": inst.symbol,
        "name": inst.name,
        "exchange": inst.exchange,
        "asset_class": inst.asset_class,
        "quote_asset": inst.quote_asset,
        "compatible": True,
        "feed_status": tick.feed_status,
        "source_note": tick.source_note,
        "spread_bps": round(spread_bps, 2),
        "lot_size": inst.lot_size,
        "tick_size": inst.tick_size,
        "market_hours": inst.market_hours,
        "reason": "Compatible" if tick.feed_status == "LIVE" else f"Compatible ({tick.feed_status})",
    }


async def emit_notification(
    db: AsyncSession,
    user_id: str,
    event_type: str,
    title: str,
    message: str,
    bot_id: Optional[str] = None,
    dedup_key: Optional[str] = None,
) -> Optional[BotNotification]:
    if dedup_key:
        existing = await db.execute(
            select(BotNotification).where(
                BotNotification.user_id == user_id,
                BotNotification.dedup_key == dedup_key,
            )
        )
        if existing.scalar_one_or_none():
            return None

    notif = BotNotification(
        user_id=user_id,
        bot_id=bot_id,
        event_type=event_type,
        title=title,
        message=message,
        dedup_key=dedup_key,
    )
    db.add(notif)
    await db.flush()
    await ws_broadcaster.broadcast(
        "bot_notification",
        {
            "id": notif.id,
            "bot_id": bot_id,
            "event_type": event_type,
            "title": title,
            "message": message,
            "created_at": notif.created_at.isoformat() if notif.created_at else datetime.now(timezone.utc).isoformat(),
        },
        user_id=user_id,
    )
    return notif


class ApexPilotBotRunner:
    """Background scheduler evaluating all ACTIVE trading bots on live candles."""

    def __init__(self) -> None:
        self._running = False
        self._task: Optional[asyncio.Task] = None
        self._eval_lock = asyncio.Lock()

    async def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._task = asyncio.create_task(self._loop())

    async def stop(self) -> None:
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass

    async def _loop(self) -> None:
        # Initial delay to let MarketDataManager populate initial snapshots
        await asyncio.sleep(3.0)
        while self._running:
            try:
                await self.evaluate_all_active_bots()
            except asyncio.CancelledError:
                break
            except Exception as exc:
                logger.error("ApexPilot bot loop error: %s", exc)
            await asyncio.sleep(5.0)

    async def evaluate_all_active_bots(self) -> None:
        if self._eval_lock.locked():
            return
        async with self._eval_lock:
            async with AsyncSessionLocal() as db:
                res = await db.execute(select(TradingBot).where(TradingBot.status == "ACTIVE"))
                bots = list(res.scalars().all())
                for bot in bots:
                    try:
                        await self.evaluate_bot(db, bot)
                    except Exception as exc:
                        logger.exception("Error evaluating bot %s: %s", bot.id, exc)
                await db.commit()

    async def evaluate_bot(self, db: AsyncSession, bot: TradingBot, force: bool = False) -> List[BotSignal]:
        """Evaluate a single bot across its configured pairs."""
        from app.apexpilot.rule_engine import evaluate_strategy_on_candles

        created_signals: List[BotSignal] = []
        scanned_notes: List[str] = []
        strat_res = await db.execute(select(Strategy).where(Strategy.id == bot.strategy_id, Strategy.user_id == bot.user_id))
        strategy = strat_res.scalar_one_or_none()
        acc_res = await db.execute(select(TradingAccount).where(TradingAccount.id == bot.account_id, TradingAccount.user_id == bot.user_id))
        account = acc_res.scalar_one_or_none()
        if not strategy or not account or account.is_trading_halted:
            return created_signals

        # Enforce approved, immutable StrategyVersion execution
        sv_res = await db.execute(
            select(StrategyVersion).where(
                StrategyVersion.strategy_id == strategy.id,
                StrategyVersion.version == bot.strategy_version,
            )
        )
        sv = sv_res.scalar_one_or_none()
        is_approved = (sv is not None and sv.approval_status == "APPROVED") or (
            strategy.approval_status == "APPROVED" and (strategy.approved_version or strategy.version) == bot.strategy_version
        )
        if not is_approved:
            bot.status = "PAUSED"
            bot.halt_reason = f"Strategy v{bot.strategy_version} is not APPROVED for execution."
            await emit_notification(
                db, bot.user_id, "RISK_LIMIT", f"{bot.name} Blocked", bot.halt_reason,
                bot_id=bot.id, dedup_key=f"unapproved-{bot.id}-v{bot.strategy_version}",
            )
            return created_signals

        config = json.loads(sv.config_json if sv else strategy.config_json)
        risk_cfg = {**DEFAULT_RISK_CONFIG, **json.loads(bot.risk_config_json)}
        stats = json.loads(bot.stats_json)
        last_bars = json.loads(bot.last_evaluated_bar_json or "{}")
        overrides = json.loads(bot.per_pair_overrides_json or "{}")

        # Check account & bot-level risk limits
        pos_res = await db.execute(select(Position).where(Position.account_id == account.id))
        positions = list(pos_res.scalars().all())
        metrics = compute_account_metrics(account, positions, market_data_manager.latest_ticks)

        if metrics["drawdown_pct"] >= risk_cfg["max_drawdown_pct"]:
            bot.status = "HALTED"
            bot.halt_reason = f"Bot max drawdown reached ({metrics['drawdown_pct']:.2f}% >= {risk_cfg['max_drawdown_pct']}%)"
            await record_risk_event(
                db, bot.user_id, "BOT_DRAWDOWN_HALT", bot.halt_reason,
                severity="CRITICAL", account_id=account.id, bot_id=bot.id,
            )
            await emit_notification(
                db, bot.user_id, "RISK_LIMIT", f"{bot.name} Halted", bot.halt_reason,
                bot_id=bot.id, dedup_key=f"halt-dd-{bot.id}-{datetime.now(timezone.utc).strftime('%Y%m%d%H')}"
            )
            return created_signals

        if metrics["daily_pnl_pct"] <= -abs(risk_cfg["max_daily_loss_pct"]):
            bot.status = "HALTED"
            bot.halt_reason = f"Bot daily loss limit reached ({metrics['daily_pnl_pct']:.2f}%)"
            await record_risk_event(
                db, bot.user_id, "BOT_DAILY_LOSS_HALT", bot.halt_reason,
                severity="CRITICAL", account_id=account.id, bot_id=bot.id,
            )
            await emit_notification(
                db, bot.user_id, "RISK_LIMIT", f"{bot.name} Halted", bot.halt_reason,
                bot_id=bot.id, dedup_key=f"halt-dl-{bot.id}-{datetime.now(timezone.utc).strftime('%Y%m%d')}"
            )
            return created_signals

        # Cooldown check
        cooldown_until = stats.get("cooldown_until")
        if cooldown_until and datetime.now(timezone.utc).isoformat() < cooldown_until:
            return created_signals

        # Determine symbols
        if bot.pairs_mode == "ALL_COMPATIBLE":
            symbols = [i.symbol for i in market_data_manager.get_instruments()]
        else:
            symbols = json.loads(bot.symbols_json)

        open_pos_count = len(positions)
        corr_counts: Dict[str, int] = {}
        for p in positions:
            g = get_correlation_group(p.symbol)
            corr_counts[g] = corr_counts.get(g, 0) + 1

        for sym in symbols[: int(risk_cfg["max_simultaneous_pairs"]) * 3]:
            compat = check_pair_compatibility(sym, bot.timeframe)
            if not compat["compatible"]:
                scanned_notes.append(f"{sym}: {compat.get('feed_status', 'UNAVAILABLE')}")
                continue

            candles = await market_data_manager.get_candles(sym, bot.timeframe, 220)
            if len(candles) < 30:
                scanned_notes.append(f"{sym}: insufficient candles")
                continue

            htf_rules = config.get("htf_rules") or []
            htf_tf = config.get("higher_timeframe_filter")
            htf_tfs = list({r.get("timeframe") for r in htf_rules if r.get("timeframe")}) if htf_rules else ([htf_tf] if htf_tf else [])
            if len(htf_tfs) > 1:
                htf_candles: Any = {
                    tf_i: await market_data_manager.get_candles(sym, tf_i, 220)
                    for tf_i in htf_tfs
                }
            elif len(htf_tfs) == 1:
                htf_candles = await market_data_manager.get_candles(sym, htf_tfs[0], 220)
            else:
                htf_candles = None

            bar_time = candles[-1].time
            if not force and last_bars.get(sym) == bar_time:
                continue  # Already evaluated this candle bar

            sig_side, satisfied, snap, reason = evaluate_strategy_on_candles(
                config, candles, htf_candles=htf_candles
            )
            last_bars[sym] = bar_time
            rsi_val = snap.get("rsi")
            rsi_txt = f"RSI {rsi_val:.1f}" if rsi_val is not None else "Scanned"
            if not sig_side:
                scanned_notes.append(f"{sym}: {rsi_txt} (waiting)")
                continue
            scanned_notes.append(f"{sym}: {sig_side} signal!")

            tick = market_data_manager.get_latest_tick(sym)
            if not tick:
                continue

            # Spread check
            spread_bps = ((tick.ask - tick.bid) / tick.price * 10000.0) if tick.price > 0 else 0.0
            pair_ovr = overrides.get(sym, {})
            sl_pct = float(pair_ovr.get("sl_pct", config.get("sl_pct", 1.5)))
            tp_pct = float(pair_ovr.get("tp_pct", config.get("tp_pct", 3.0)))
            trail_pct = pair_ovr.get("trailing_stop_pct", config.get("trailing_stop_pct"))
            risk_pct = float(pair_ovr.get("risk_per_trade_pct", risk_cfg["risk_per_trade_pct"]))
            lev = min(float(pair_ovr.get("leverage", 1.0)), float(risk_cfg["max_leverage"]), account.max_leverage)

            entry_ref = tick.ask if sig_side == "BUY" else tick.bid
            from app.apexpilot.rule_engine import compute_sl_tp_prices
            sl_price, tp_price, tp_targets, sl_err = compute_sl_tp_prices(
                entry_ref, sig_side, {**config, "sl_pct": sl_pct, "tp_pct": tp_pct}, atr_value=snap.get("atr")
            )
            if sl_err or sl_price is None or tp_price is None:
                skip_reason: Optional[str] = f"Skipped: {sl_err or 'Invalid SL/TP calculation.'}"
                rr = None
            else:
                skip_reason = None
                sl_dist_pct = abs(entry_ref - sl_price) / entry_ref * 100.0 if entry_ref > 0 else sl_pct
                rr = round(tp_pct / sl_dist_pct, 2) if sl_dist_pct > 0 else None
            if spread_bps > float(risk_cfg["max_spread_bps"]):
                skip_reason = f"Skipped: spread {spread_bps:.1f} bps exceeds max {risk_cfg['max_spread_bps']} bps."
            elif open_pos_count >= int(risk_cfg["max_open_positions"]):
                skip_reason = f"Skipped: max open positions ({risk_cfg['max_open_positions']}) reached."
            elif int(stats.get("daily_trades_today", 0)) >= int(risk_cfg["max_daily_trades"]):
                skip_reason = f"Skipped: max daily trades ({risk_cfg['max_daily_trades']}) reached."
            else:
                # Multi-Pair Correlation Guard
                grp = get_correlation_group(sym)
                corr_count = corr_counts.get(grp, 0)
                if corr_count >= int(risk_cfg["max_correlated_positions"]):
                    skip_reason = (
                        f"Skipped by Correlation Guard: already holding {corr_count} correlated position(s) in {grp}."
                    )

            stats["signals_count"] = int(stats.get("signals_count", 0)) + 1

            if skip_reason:
                sig_rec = BotSignal(
                    bot_id=bot.id,
                    user_id=bot.user_id,
                    bot_name=bot.name,
                    strategy_name=strategy.name,
                    symbol=sym,
                    timeframe=bot.timeframe,
                    side=sig_side,
                    action="SKIPPED",
                    price=entry_ref,
                    stop_loss=sl_price,
                    take_profit=tp_price,
                    risk_reward=rr,
                    reason_text=f"{reason} | {skip_reason}",
                    satisfied_conditions_json=json.dumps(satisfied),
                    indicator_values_json=json.dumps({k: round(v, 4) for k, v in snap.items() if v is not None}),
                    bar_time=bar_time,
                )
                db.add(sig_rec)
                created_signals.append(sig_rec)
                continue

            # Calculate dynamic volatility-aware quantity capped by per-bot capital allocation
            inst = market_data_manager.get_instrument(sym)
            fx = market_data_manager.get_fx_rate_to_usd(inst.quote_asset if inst else "USD")
            cap_alloc = float(risk_cfg.get("capital_allocation") or metrics["equity"])
            effective_equity = min(metrics["equity"], max(100.0, cap_alloc))
            sizing = compute_dynamic_position_size(
                equity=effective_equity,
                buying_power=min(metrics["buying_power"], effective_equity),
                risk_pct=risk_pct,
                entry_price=entry_ref,
                stop_loss_price=sl_price,
                fx_rate=fx,
                atr_value=snap.get("atr"),
                precision=inst.qty_precision if inst else 4,
            )
            qty = sizing["qty"]
            if qty <= 0:
                continue

            client_oid = f"apx-{bot.id[:8]}-{sym}-{bar_time}"
            try:
                order = await execution_engine.submit_order(
                    db,
                    account,
                    OrderCreate(
                        account_id=account.id,
                        symbol=sym,
                        side=sig_side,
                        order_type="MARKET",
                        quantity=qty,
                        leverage=lev,
                        stop_loss=sl_price,
                        take_profit=tp_price,
                        trailing_stop_pct=float(trail_pct) if trail_pct else None,
                        client_order_id=client_oid,
                        strategy_tag=strategy.name,
                        notes=f"ApexPilot Bot '{bot.name}': {reason}",
                    ),
                )
                if tp_targets:
                    pos_res = await db.execute(
                        select(Position).where(Position.account_id == account.id, Position.symbol == sym)
                    )
                    opened_pos = pos_res.scalar_one_or_none()
                    if opened_pos:
                        opened_pos.tp_targets_json = json.dumps(tp_targets)
                        opened_pos.initial_quantity = opened_pos.quantity
                        opened_pos.executed_tp_indices_json = "[]"

                stats["trades_count"] = int(stats.get("trades_count", 0)) + 1
                stats["daily_trades_today"] = int(stats.get("daily_trades_today", 0)) + 1
                open_pos_count += 1
                grp = get_correlation_group(sym)
                corr_counts[grp] = corr_counts.get(grp, 0) + 1

                sig_rec = BotSignal(
                    bot_id=bot.id,
                    user_id=bot.user_id,
                    bot_name=bot.name,
                    strategy_name=strategy.name,
                    symbol=sym,
                    timeframe=bot.timeframe,
                    side=sig_side,
                    action="EXECUTED",
                    price=order.avg_fill_price or entry_ref,
                    stop_loss=sl_price,
                    take_profit=tp_price,
                    risk_reward=rr,
                    reason_text=reason,
                    satisfied_conditions_json=json.dumps(satisfied),
                    indicator_values_json=json.dumps({k: round(v, 4) for k, v in snap.items() if v is not None}),
                    order_id=order.id,
                    bar_time=bar_time,
                )
                db.add(sig_rec)
                created_signals.append(sig_rec)

                await emit_notification(
                    db,
                    bot.user_id,
                    "TRADE_ENTERED",
                    f"{bot.name}: {sig_side} {sym}",
                    f"Entered {sig_side} {qty} {sym} @ {order.avg_fill_price or entry_ref} ({reason})",
                    bot_id=bot.id,
                    dedup_key=f"sig-{client_oid}",
                )
                await ws_broadcaster.broadcast(
                    "bot_signal",
                    {
                        "bot_id": bot.id,
                        "bot_name": bot.name,
                        "strategy_name": strategy.name,
                        "symbol": sym,
                        "timeframe": bot.timeframe,
                        "side": sig_side,
                        "action": "EXECUTED",
                        "price": order.avg_fill_price or entry_ref,
                        "stop_loss": sl_price,
                        "take_profit": tp_price,
                        "reason_text": reason,
                        "bar_time": bar_time,
                    },
                    user_id=bot.user_id,
                )
            except Exception as exc:
                sig_rec = BotSignal(
                    bot_id=bot.id,
                    user_id=bot.user_id,
                    bot_name=bot.name,
                    strategy_name=strategy.name,
                    symbol=sym,
                    timeframe=bot.timeframe,
                    side=sig_side,
                    action="REJECTED",
                    price=entry_ref,
                    stop_loss=sl_price,
                    take_profit=tp_price,
                    risk_reward=rr,
                    reason_text=f"{reason} | Rejected: {exc}",
                    satisfied_conditions_json=json.dumps(satisfied),
                    indicator_values_json=json.dumps({k: round(v, 4) for k, v in snap.items() if v is not None}),
                    bar_time=bar_time,
                )
                db.add(sig_rec)
                created_signals.append(sig_rec)

        stats["last_scan_at"] = datetime.now(timezone.utc).isoformat()
        if scanned_notes:
            stats["last_scan_summary"] = " | ".join(scanned_notes[:3])
        elif not stats.get("last_scan_summary"):
            stats["last_scan_summary"] = "Monitoring live bars"
        bot.stats_json = json.dumps(stats)
        bot.last_evaluated_bar_json = json.dumps(last_bars)
        return created_signals


bot_runner = ApexPilotBotRunner()
