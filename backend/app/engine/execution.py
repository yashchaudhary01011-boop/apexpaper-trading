import asyncio
import logging
from datetime import datetime, timezone
from typing import Optional
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import AsyncSessionLocal
from app.engine.pnl import compute_account_metrics, compute_position_metrics_at
from app.engine.risk import evaluate_account_risk, record_risk_event
from app.market_data.base import NormalizedTick
from app.market_data.manager import market_data_manager
from app.models.account import TradingAccount
from app.models.order import Fill, Order
from app.models.position import Position
from app.models.simulator_config import SimulatorConfig
from app.models.trade import Trade
from app.schemas.order import OrderCreate
from app.services.ws_broadcaster import ws_broadcaster

logger = logging.getLogger(__name__)


async def get_or_create_sim_config(db: AsyncSession) -> SimulatorConfig:
    res = await db.execute(select(SimulatorConfig).where(SimulatorConfig.id == 1))
    cfg = res.scalar_one_or_none()
    if not cfg:
        cfg = SimulatorConfig(id=1)
        db.add(cfg)
        await db.commit()
        await db.refresh(cfg)
    return cfg


class ExecutionEngine:
    """Server-side realistic paper trading execution engine."""

    def __init__(self) -> None:
        self._tick_lock = asyncio.Lock()
        self._pending_ticks: dict[str, NormalizedTick] = {}
        self._processing_symbols: set[str] = set()

    @staticmethod
    def _compute_initial_trailing_stop(
        side: str, price: float, trailing_stop_pct: Optional[float]
    ) -> tuple[Optional[float], Optional[float]]:
        if not trailing_stop_pct:
            return None, None
        if side == "LONG":
            return price, round(price * (1.0 - trailing_stop_pct / 100.0), 6)
        return price, round(price * (1.0 + trailing_stop_pct / 100.0), 6)

    async def submit_order(
        self, db: AsyncSession, account: TradingAccount, payload: OrderCreate
    ) -> Order:
        symbol = payload.symbol.upper()
        inst = market_data_manager.get_instrument(symbol)
        if not inst:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unsupported instrument symbol: {symbol}",
            )

        # Duplicate client_order_id protection
        if payload.client_order_id:
            dup = await db.execute(
                select(Order).where(
                    Order.account_id == account.id,
                    Order.client_order_id == payload.client_order_id,
                )
            )
            existing = dup.scalar_one_or_none()
            if existing:
                return existing

        # Validate order parameters
        if payload.order_type in ("LIMIT", "STOP_LIMIT") and not payload.limit_price:
            raise HTTPException(status_code=400, detail="limit_price is required for LIMIT/STOP_LIMIT orders.")
        if payload.order_type in ("STOP", "STOP_LIMIT") and not payload.stop_price:
            raise HTTPException(status_code=400, detail="stop_price is required for STOP/STOP_LIMIT orders.")
        if payload.leverage > account.max_leverage:
            raise HTTPException(
                status_code=400,
                detail=f"Requested leverage {payload.leverage}x exceeds account max {account.max_leverage}x.",
            )

        cfg = await get_or_create_sim_config(db)

        # Check market data freshness
        is_fresh, age_ms = market_data_manager.is_data_fresh(symbol, cfg.stale_feed_threshold_ms)
        tick = market_data_manager.get_latest_tick(symbol)
        if tick is None or (cfg.reject_on_stale_feed and not is_fresh):
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"Market data for {symbol} is unavailable or stale (age={age_ms}ms).",
            )

        # Check risk rules
        pos_res = await db.execute(select(Position).where(Position.account_id == account.id))
        positions = list(pos_res.scalars().all())
        should_halt, halt_reason = evaluate_account_risk(account, positions, market_data_manager.latest_ticks)
        if should_halt:
            account.is_trading_halted = True
            account.halt_reason = halt_reason
            await record_risk_event(
                db,
                user_id=account.user_id,
                event_type="ACCOUNT_HALT",
                message=halt_reason or "Account risk limit reached",
                severity="CRITICAL",
                account_id=account.id,
                symbol=symbol,
            )
            await db.commit()
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=halt_reason)

        # Check buying power / margin for new exposure (normalized to USD)
        fx = market_data_manager.get_fx_rate_to_usd(inst.quote_asset)
        est_price = payload.limit_price or payload.stop_price or tick.price
        required_margin = (payload.quantity * est_price * fx) / payload.leverage
        metrics = compute_account_metrics(account, positions, market_data_manager.latest_ticks)
        free_margin = metrics["equity"] - metrics["margin_used"]

        # Allow risk-reducing orders even if free margin is tight
        same_sym_pos = next((p for p in positions if p.symbol == symbol), None)
        is_reducing = same_sym_pos and (
            (same_sym_pos.side == "LONG" and payload.side == "SELL")
            or (same_sym_pos.side == "SHORT" and payload.side == "BUY")
        )
        if not is_reducing and required_margin > free_margin:
            raise HTTPException(
                status_code=400,
                detail=f"Insufficient free margin: required ${required_margin:,.2f}, available ${free_margin:,.2f}.",
            )

        order = Order(
            account_id=account.id,
            client_order_id=payload.client_order_id,
            symbol=symbol,
            asset_class=inst.asset_class,
            side=payload.side,
            order_type=payload.order_type,
            status="PENDING",
            quantity=payload.quantity,
            filled_quantity=0.0,
            remaining_quantity=payload.quantity,
            leverage=payload.leverage,
            limit_price=payload.limit_price,
            stop_price=payload.stop_price,
            stop_loss=payload.stop_loss,
            take_profit=payload.take_profit,
            trailing_stop_pct=payload.trailing_stop_pct,
            strategy_tag=payload.strategy_tag,
            notes=payload.notes,
        )
        db.add(order)
        await db.flush()

        # Simulate realistic execution latency before evaluating immediate fill
        if cfg.simulated_latency_ms > 0 and payload.order_type == "MARKET":
            await asyncio.sleep(cfg.simulated_latency_ms / 1000.0)
            tick = market_data_manager.get_latest_tick(symbol) or tick

        await self._evaluate_order_on_tick(db, account, order, tick, cfg)
        await db.commit()
        await db.refresh(order)

        await self._broadcast_account_state(db, account.id)
        return order

    def _calculate_fill_price(
        self, order: Order, tick: NormalizedTick, fill_qty: float, cfg: SimulatorConfig
    ) -> tuple[float, float, float]:
        """Return (fill_price, spread_cost_usd, slippage_cost_usd)."""
        mid = tick.price
        min_half_spread = mid * (cfg.default_spread_bps / 10000.0) / 2.0
        bid = min(tick.bid, mid - min_half_spread) if tick.bid > 0 else (mid - min_half_spread)
        ask = max(tick.ask, mid + min_half_spread) if tick.ask > 0 else (mid + min_half_spread)

        base_price = ask if order.side == "BUY" else bid
        spread_cost = abs(base_price - mid) * fill_qty

        # Slippage: MARKET / triggered STOP suffer base + size impact slippage
        if order.order_type in ("MARKET", "STOP"):
            notional = fill_qty * base_price
            size_impact_bps = (notional / 100000.0) * cfg.volatility_slippage_factor
            slippage_bps = cfg.base_slippage_bps + size_impact_bps
            slip_mult = slippage_bps / 10000.0
            if order.side == "BUY":
                fill_price = base_price * (1.0 + slip_mult)
            else:
                fill_price = base_price * (1.0 - slip_mult)
            slippage_cost = abs(fill_price - base_price) * fill_qty
        else:
            # LIMIT / STOP_LIMIT fills at limit price or better
            if order.limit_price is not None:
                if order.side == "BUY":
                    fill_price = min(base_price, order.limit_price)
                else:
                    fill_price = max(base_price, order.limit_price)
            else:
                fill_price = base_price
            slippage_cost = 0.0

        return round(fill_price, 6), round(spread_cost, 4), round(slippage_cost, 4)

    async def _evaluate_order_on_tick(
        self,
        db: AsyncSession,
        account: TradingAccount,
        order: Order,
        tick: NormalizedTick,
        cfg: SimulatorConfig,
    ) -> bool:
        """Evaluate whether `order` should fill (fully or partially) at `tick`. Returns True if filled."""
        if order.status in ("FILLED", "CANCELLED", "REJECTED") or order.remaining_quantity <= 0:
            return False

        should_fill = False
        if order.order_type == "MARKET":
            should_fill = True
        elif order.order_type == "LIMIT" and order.limit_price is not None:
            if order.side == "BUY" and tick.ask <= order.limit_price:
                should_fill = True
            elif order.side == "SELL" and tick.bid >= order.limit_price:
                should_fill = True
        elif order.order_type == "STOP" and order.stop_price is not None:
            if order.side == "BUY" and tick.ask >= order.stop_price:
                should_fill = True
            elif order.side == "SELL" and tick.bid <= order.stop_price:
                should_fill = True
        elif order.order_type == "STOP_LIMIT" and order.stop_price is not None and order.limit_price is not None:
            if not order.is_triggered:
                triggered = (order.side == "BUY" and tick.ask >= order.stop_price) or (
                    order.side == "SELL" and tick.bid <= order.stop_price
                )
                if triggered:
                    order.is_triggered = True
            if order.is_triggered:
                if (order.side == "BUY" and tick.ask <= order.limit_price) or (
                    order.side == "SELL" and tick.bid >= order.limit_price
                ):
                    should_fill = True

        if not should_fill:
            return False

        # Partial fill simulation for large notional orders
        notional = order.remaining_quantity * tick.price
        fill_qty = order.remaining_quantity
        if cfg.enable_partial_fills and notional > cfg.partial_fill_notional_threshold:
            fill_qty = round(order.remaining_quantity * cfg.partial_fill_ratio, 6)
            if fill_qty <= 0:
                fill_qty = order.remaining_quantity

        fill_price, spread_cost, slippage_cost = self._calculate_fill_price(order, tick, fill_qty, cfg)
        inst = market_data_manager.get_instrument(order.symbol)
        fx = market_data_manager.get_fx_rate_to_usd(inst.quote_asset if inst else "USD")
        is_maker = order.order_type == "LIMIT" or (order.order_type == "STOP_LIMIT" and order.is_triggered)
        fee_bps = cfg.maker_fee_bps if is_maker else cfg.taker_fee_bps
        fee = round(fill_qty * fill_price * fx * (fee_bps / 10000.0), 4)
        spread_cost = round(spread_cost * fx, 4)
        slippage_cost = round(slippage_cost * fx, 4)

        fill = Fill(
            order_id=order.id,
            account_id=account.id,
            symbol=order.symbol,
            side=order.side,
            quantity=fill_qty,
            fill_price=fill_price,
            market_bid=tick.bid,
            market_ask=tick.ask,
            fee=fee,
            slippage_cost=slippage_cost,
            spread_cost=spread_cost,
            latency_ms=cfg.simulated_latency_ms,
        )
        db.add(fill)

        prev_filled = order.filled_quantity
        new_filled = prev_filled + fill_qty
        if order.avg_fill_price and prev_filled > 0:
            order.avg_fill_price = (order.avg_fill_price * prev_filled + fill_price * fill_qty) / new_filled
        else:
            order.avg_fill_price = fill_price

        order.filled_quantity = round(new_filled, 8)
        order.remaining_quantity = max(0.0, round(order.quantity - order.filled_quantity, 8))
        order.fee_paid = round(order.fee_paid + fee, 4)
        order.slippage_cost = round(order.slippage_cost + slippage_cost, 4)
        order.spread_cost = round(order.spread_cost + spread_cost, 4)
        order.simulated_latency_ms = cfg.simulated_latency_ms
        order.status = "FILLED" if order.remaining_quantity <= 1e-8 else "PARTIALLY_FILLED"
        if order.status == "FILLED":
            order.remaining_quantity = 0.0

        await self._apply_fill_to_position(db, account, order, fill_qty, fill_price, fee)
        return True

    async def _apply_fill_to_position(
        self,
        db: AsyncSession,
        account: TradingAccount,
        order: Order,
        fill_qty: float,
        fill_price: float,
        fee: float,
        close_reason: str = "MANUAL",
    ) -> None:
        res = await db.execute(
            select(Position).where(Position.account_id == account.id, Position.symbol == order.symbol)
        )
        pos = res.scalar_one_or_none()
        desired_side = "LONG" if order.side == "BUY" else "SHORT"
        inst = market_data_manager.get_instrument(order.symbol)
        fx = market_data_manager.get_fx_rate_to_usd(inst.quote_asset if inst else "USD")

        # Deduct trading fee from balance
        account.balance = round(account.balance - fee, 4)
        account.total_fees_paid = round(account.total_fees_paid + fee, 4)

        if pos is None:
            # Open new position
            margin = round((fill_qty * fill_price * fx) / order.leverage, 4)
            extreme_price, trailing_price = self._compute_initial_trailing_stop(
                desired_side, fill_price, order.trailing_stop_pct
            )
            pos = Position(
                account_id=account.id,
                symbol=order.symbol,
                asset_class=order.asset_class,
                side=desired_side,
                quantity=fill_qty,
                avg_entry_price=fill_price,
                leverage=order.leverage,
                margin_used=margin,
                stop_loss=order.stop_loss,
                take_profit=order.take_profit,
                trailing_stop_pct=order.trailing_stop_pct,
                trailing_extreme_price=extreme_price,
                trailing_stop_price=trailing_price,
                total_fees=fee,
                strategy_tag=order.strategy_tag,
                notes=order.notes,
            )
            db.add(pos)
            return

        if pos.side == desired_side:
            # Increase existing position
            total_qty = pos.quantity + fill_qty
            pos.avg_entry_price = (pos.avg_entry_price * pos.quantity + fill_price * fill_qty) / total_qty
            pos.quantity = round(total_qty, 8)
            pos.leverage = order.leverage
            pos.margin_used = round((pos.quantity * pos.avg_entry_price * fx) / pos.leverage, 4)
            pos.total_fees = round(pos.total_fees + fee, 4)
            if order.stop_loss is not None:
                pos.stop_loss = order.stop_loss
            if order.take_profit is not None:
                pos.take_profit = order.take_profit
            if order.trailing_stop_pct is not None:
                pos.trailing_stop_pct = order.trailing_stop_pct
                extreme_price, trailing_price = self._compute_initial_trailing_stop(
                    desired_side, fill_price, order.trailing_stop_pct
                )
                pos.trailing_extreme_price = extreme_price
                pos.trailing_stop_price = trailing_price
            return

        # Opposite side: close or reduce existing position
        close_qty = min(pos.quantity, fill_qty)
        if pos.side == "LONG":
            gross_pnl = (fill_price - pos.avg_entry_price) * close_qty * fx
        else:
            gross_pnl = (pos.avg_entry_price - fill_price) * close_qty * fx

        net_pnl = gross_pnl - fee
        account.balance = round(account.balance + gross_pnl, 4)
        account.realized_pnl = round(account.realized_pnl + net_pnl, 4)

        initial_risk = None
        r_multiple = None
        if pos.stop_loss:
            risk_per_unit = abs(pos.avg_entry_price - pos.stop_loss) * fx
            if risk_per_unit > 0:
                initial_risk = round(risk_per_unit * close_qty, 2)
                r_multiple = round(net_pnl / initial_risk, 2)

        closed_margin = (close_qty * pos.avg_entry_price * fx) / max(pos.leverage, 1.0)
        return_pct = (net_pnl / closed_margin * 100.0) if closed_margin > 0 else 0.0

        trade = Trade(
            account_id=account.id,
            symbol=pos.symbol,
            asset_class=pos.asset_class,
            side=pos.side,
            quantity=close_qty,
            entry_price=round(pos.avg_entry_price, 6),
            exit_price=round(fill_price, 6),
            leverage=pos.leverage,
            gross_pnl=round(gross_pnl, 4),
            fees=round(fee, 4),
            net_pnl=round(net_pnl, 4),
            return_pct=round(return_pct, 2),
            r_multiple=r_multiple,
            initial_risk_usd=initial_risk,
            close_reason=close_reason,
            strategy_tag=pos.strategy_tag or order.strategy_tag,
            notes=pos.notes or order.notes,
            opened_at=pos.opened_at,
        )
        db.add(trade)

        remaining_pos_qty = round(pos.quantity - close_qty, 8)
        excess_order_qty = round(fill_qty - close_qty, 8)

        if remaining_pos_qty <= 1e-8:
            await db.delete(pos)
            # If order reversed the position, open the excess on the new side
            if excess_order_qty > 1e-8:
                new_margin = round((excess_order_qty * fill_price * fx) / order.leverage, 4)
                new_pos = Position(
                    account_id=account.id,
                    symbol=order.symbol,
                    asset_class=order.asset_class,
                    side=desired_side,
                    quantity=excess_order_qty,
                    avg_entry_price=fill_price,
                    leverage=order.leverage,
                    margin_used=new_margin,
                    stop_loss=order.stop_loss,
                    take_profit=order.take_profit,
                    trailing_stop_pct=order.trailing_stop_pct,
                    strategy_tag=order.strategy_tag,
                    notes=order.notes,
                )
                db.add(new_pos)
        else:
            pos.quantity = remaining_pos_qty
            pos.margin_used = round((pos.quantity * pos.avg_entry_price * fx) / pos.leverage, 4)

    async def close_position(
        self,
        db: AsyncSession,
        account: TradingAccount,
        position: Position,
        reason: str = "MANUAL",
        close_quantity: Optional[float] = None,
    ) -> Trade:
        tick = market_data_manager.get_latest_tick(position.symbol)
        if not tick:
            raise HTTPException(status_code=503, detail=f"No live market price for {position.symbol}")

        qty_to_close = (
            min(position.quantity, close_quantity)
            if close_quantity is not None and close_quantity > 0
            else position.quantity
        )

        cfg = await get_or_create_sim_config(db)
        close_side = "SELL" if position.side == "LONG" else "BUY"
        synthetic_order = Order(
            account_id=account.id,
            symbol=position.symbol,
            asset_class=position.asset_class,
            side=close_side,
            order_type="MARKET",
            status="FILLED",
            quantity=qty_to_close,
            filled_quantity=qty_to_close,
            remaining_quantity=0.0,
            leverage=position.leverage,
            strategy_tag=position.strategy_tag,
            notes=position.notes,
        )
        fill_price, spread_cost, slippage_cost = self._calculate_fill_price(
            synthetic_order, tick, qty_to_close, cfg
        )
        inst = market_data_manager.get_instrument(position.symbol)
        fx = market_data_manager.get_fx_rate_to_usd(inst.quote_asset if inst else "USD")
        fee = round(qty_to_close * fill_price * fx * (cfg.taker_fee_bps / 10000.0), 4)
        synthetic_order.avg_fill_price = fill_price
        synthetic_order.fee_paid = fee
        synthetic_order.slippage_cost = round(slippage_cost * fx, 4)
        synthetic_order.spread_cost = round(spread_cost * fx, 4)
        account.total_fees_paid = round(account.total_fees_paid + fee, 4)
        db.add(synthetic_order)
        await db.flush()

        await self._apply_fill_to_position(
            db, account, synthetic_order, qty_to_close, fill_price, fee, close_reason=reason
        )
        await db.commit()

        trade_res = await db.execute(
            select(Trade).where(Trade.account_id == account.id).order_by(Trade.closed_at.desc()).limit(1)
        )
        trade = trade_res.scalar_one()
        await self._broadcast_account_state(db, account.id)
        return trade

    async def on_market_tick(self, tick: NormalizedTick) -> None:
        """Called on every incoming tick: triggers pending orders, SL/TP/trailing stops, and broadcasts."""
        await ws_broadcaster.broadcast(
            "tick",
            {
                "symbol": tick.symbol,
                "provider": tick.provider,
                "price": tick.price,
                "bid": tick.bid,
                "ask": tick.ask,
                "volume_24h": tick.volume_24h,
                "change_24h_pct": tick.change_24h_pct,
                "high_24h": tick.high_24h,
                "low_24h": tick.low_24h,
                "timestamp_ms": tick.timestamp_ms,
                "is_live": tick.is_live,
                "feed_status": tick.feed_status,
                "source_note": tick.source_note,
            },
        )

        self._pending_ticks[tick.symbol] = tick
        if tick.symbol in self._processing_symbols:
            return

        self._processing_symbols.add(tick.symbol)
        try:
            while tick.symbol in self._pending_ticks:
                current_tick = self._pending_ticks.pop(tick.symbol)
                await self._evaluate_tick_in_db(current_tick)
        finally:
            self._processing_symbols.discard(tick.symbol)

    async def _evaluate_tick_in_db(self, tick: NormalizedTick) -> None:
        async with self._tick_lock:
            async with AsyncSessionLocal() as db:
                cfg = await get_or_create_sim_config(db)
                touched_accounts: set[str] = set()

                # 1. Evaluate pending / partially-filled orders for this symbol
                ord_res = await db.execute(
                    select(Order).where(
                        Order.symbol == tick.symbol,
                        Order.status.in_(["PENDING", "PARTIALLY_FILLED"]),
                    )
                )
                pending_orders = list(ord_res.scalars().all())
                for order in pending_orders:
                    acc_res = await db.execute(
                        select(TradingAccount).where(TradingAccount.id == order.account_id)
                    )
                    account = acc_res.scalar_one_or_none()
                    if account and not account.is_trading_halted and await self._evaluate_order_on_tick(db, account, order, tick, cfg):
                        touched_accounts.add(account.id)

                # 2. Evaluate SL / TP / Trailing Stops / Liquidation on open positions
                pos_res = await db.execute(select(Position).where(Position.symbol == tick.symbol))
                open_positions = list(pos_res.scalars().all())
                for pos in open_positions:
                    close_reason: Optional[str] = None
                    # Update trailing stop
                    if pos.trailing_stop_pct:
                        if pos.side == "LONG":
                            if pos.trailing_extreme_price is None or tick.bid > pos.trailing_extreme_price:
                                pos.trailing_extreme_price = tick.bid
                                new_ts = tick.bid * (1.0 - pos.trailing_stop_pct / 100.0)
                                if pos.trailing_stop_price is None or new_ts > pos.trailing_stop_price:
                                    pos.trailing_stop_price = round(new_ts, 6)
                            if pos.trailing_stop_price and tick.bid <= pos.trailing_stop_price:
                                close_reason = "TRAILING_STOP"
                        else:
                            if pos.trailing_extreme_price is None or tick.ask < pos.trailing_extreme_price:
                                pos.trailing_extreme_price = tick.ask
                                new_ts = tick.ask * (1.0 + pos.trailing_stop_pct / 100.0)
                                if pos.trailing_stop_price is None or new_ts < pos.trailing_stop_price:
                                    pos.trailing_stop_price = round(new_ts, 6)
                            if pos.trailing_stop_price and tick.ask >= pos.trailing_stop_price:
                                close_reason = "TRAILING_STOP"

                    # Check SL & TP
                    if not close_reason:
                        if pos.side == "LONG":
                            if pos.stop_loss and tick.bid <= pos.stop_loss:
                                close_reason = "STOP_LOSS"
                            elif pos.take_profit and tick.bid >= pos.take_profit:
                                close_reason = "TAKE_PROFIT"
                        else:
                            if pos.stop_loss and tick.ask >= pos.stop_loss:
                                close_reason = "STOP_LOSS"
                            elif pos.take_profit and tick.ask <= pos.take_profit:
                                close_reason = "TAKE_PROFIT"

                    # Check Liquidation
                    if not close_reason:
                        _, _, liq_price = compute_position_metrics_at(
                            pos, tick.price, cfg.maintenance_margin_pct
                        )
                        if liq_price is not None:
                            if (pos.side == "LONG" and tick.price <= liq_price) or (
                                pos.side == "SHORT" and tick.price >= liq_price
                            ):
                                close_reason = "LIQUIDATION"

                    if close_reason:
                        acc_res = await db.execute(
                            select(TradingAccount).where(TradingAccount.id == pos.account_id)
                        )
                        account = acc_res.scalar_one_or_none()
                        if account:
                            await self.close_position(db, account, pos, reason=close_reason)
                            touched_accounts.add(account.id)
                    elif getattr(pos, "tp_targets_json", None):
                        # Multi-TP partial exits (checked only if SL / Trailing / Liq did not hit)
                        targets = json.loads(pos.tp_targets_json or "[]")
                        executed = set(json.loads(pos.executed_tp_indices_json or "[]"))
                        orig_qty = pos.initial_quantity or pos.quantity
                        for tgt in targets:
                            idx = int(tgt["index"])
                            if idx in executed or pos.quantity <= 0:
                                continue
                            hit = (pos.side == "LONG" and tick.bid >= tgt["price"]) or (
                                pos.side == "SHORT" and tick.ask <= tgt["price"]
                            )
                            if hit:
                                is_last = idx == targets[-1]["index"]
                                close_qty = pos.quantity if is_last else min(pos.quantity, round(orig_qty * (float(tgt["close_pct"]) / 100.0), 6))
                                if close_qty > 0:
                                    acc_res = await db.execute(
                                        select(TradingAccount).where(TradingAccount.id == pos.account_id)
                                    )
                                    account = acc_res.scalar_one_or_none()
                                    if account:
                                        executed.add(idx)
                                        pos.executed_tp_indices_json = json.dumps(sorted(executed))
                                        await self.close_position(db, account, pos, close_quantity=close_qty, reason=f"TAKE_PROFIT_{idx + 1}")
                                        touched_accounts.add(account.id)
                                        break

                if pending_orders or open_positions:
                    await db.commit()

                for acc_id in touched_accounts:
                    await self._broadcast_account_state(db, acc_id)

    async def _broadcast_account_state(self, db: AsyncSession, account_id: str) -> None:
        acc_res = await db.execute(select(TradingAccount).where(TradingAccount.id == account_id))
        account = acc_res.scalar_one_or_none()
        if not account:
            return
        pos_res = await db.execute(select(Position).where(Position.account_id == account_id))
        positions = list(pos_res.scalars().all())
        metrics = compute_account_metrics(account, positions, market_data_manager.latest_ticks)
        if metrics["peak_equity"] > account.peak_equity:
            account.peak_equity = metrics["peak_equity"]
            await db.commit()

        await ws_broadcaster.broadcast(
            "account_update",
            {
                "account_id": account.id,
                "balance": account.balance,
                "realized_pnl": account.realized_pnl,
                **metrics,
            },
            user_id=account.user_id,
        )


execution_engine = ExecutionEngine()
