"""Live Order Flow (Candle Footprint) & Level-2 Order Book Liquidity Service.

Collects exact trade-by-trade aggressor data (BUY vs SELL) and Level-2 order book
depth from live Crypto exchanges (Binance aggTrade+depth20 with Coinbase matches+level2
fallback). Never fabricates order flow for NSE/MCX/Forex instruments.
"""
import asyncio
import json
import logging
import math
from collections import defaultdict, deque
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Deque, Dict, List, Optional, Tuple

import httpx
import websockets

from app.market_data.manager import TIMEFRAME_SECONDS, market_data_manager

logger = logging.getLogger(__name__)

BINANCE_REST = "https://api.binance.com"
COINBASE_REST = "https://api.exchange.coinbase.com"
COINBASE_WS = "wss://ws-feed.exchange.coinbase.com"

DEFAULT_BUCKET_STEPS: Dict[str, float] = {
    "BTC-USD": 10.0,
    "ETH-USD": 1.0,
    "SOL-USD": 0.25,
    "BNB-USD": 0.5,
    "XRP-USD": 0.002,
    "ADA-USD": 0.002,
    "DOGE-USD": 0.0005,
    "AVAX-USD": 0.1,
    "LINK-USD": 0.05,
    "DOT-USD": 0.02,
}


@dataclass
class TradeTick:
    time_sec: float
    price: float
    qty: float
    side: str  # "BUY" (taker buy / ask hit) or "SELL" (taker sell / bid hit)


class OrderFlowService:
    """Tracks live & recent exact trades and L2 order book depth for crypto symbols."""

    def __init__(self) -> None:
        self._trades: Dict[str, Deque[TradeTick]] = defaultdict(lambda: deque(maxlen=15000))
        self._bids: Dict[str, Dict[float, float]] = defaultdict(dict)
        self._asks: Dict[str, Dict[float, float]] = defaultdict(dict)
        self._sources: Dict[str, str] = {}
        self._seeded: set[str] = set()
        self._stream_tasks: Dict[str, asyncio.Task] = {}
        self._lock = asyncio.Lock()

    def default_step(self, symbol: str) -> float:
        if symbol in DEFAULT_BUCKET_STEPS:
            return DEFAULT_BUCKET_STEPS[symbol]
        inst = market_data_manager.get_instrument(symbol)
        if inst and inst.tick_size > 0:
            return max(inst.tick_size * 10.0, 0.01)
        return 1.0

    def _bucket_price(self, price: float, step: float) -> float:
        if step <= 0:
            return price
        decimals = max(0, min(6, -int(math.floor(math.log10(step))) + 1)) if step < 1 else 2
        return round(math.floor(price / step) * step, decimals)

    async def ensure_symbol_active(self, symbol: str) -> None:
        sym = symbol.upper()
        inst = market_data_manager.get_instrument(sym)
        if not inst or inst.asset_class != "crypto":
            return

        if sym not in self._seeded:
            await self._seed_initial_data(sym, inst.provider_symbol)
            self._seeded.add(sym)

        task = self._stream_tasks.get(sym)
        if task is None or task.done():
            self._stream_tasks[sym] = asyncio.create_task(self._run_coinbase_stream(sym))

    async def _seed_initial_data(self, symbol: str, binance_sym: str) -> None:
        """Seed recent exact trades & L2 book from Binance REST, falling back to Coinbase REST."""
        async with httpx.AsyncClient(timeout=8.0) as client:
            # 1. Try Binance aggTrades + depth (1000 recent exact trades)
            try:
                t_resp, d_resp = await asyncio.gather(
                    client.get(f"{BINANCE_REST}/api/v3/aggTrades", params={"symbol": binance_sym, "limit": 1000}),
                    client.get(f"{BINANCE_REST}/api/v3/depth", params={"symbol": binance_sym, "limit": 50}),
                )
                if t_resp.status_code == 200 and d_resp.status_code == 200:
                    raw_trades = t_resp.json()
                    raw_depth = d_resp.json()
                    async with self._lock:
                        buf = self._trades[symbol]
                        buf.clear()
                        for r in raw_trades:
                            side = "SELL" if bool(r["m"]) else "BUY"
                            buf.append(
                                TradeTick(
                                    time_sec=float(r["T"]) / 1000.0,
                                    price=float(r["p"]),
                                    qty=float(r["q"]),
                                    side=side,
                                )
                            )
                        self._bids[symbol] = {float(p): float(q) for p, q in raw_depth.get("bids", []) if float(q) > 0}
                        self._asks[symbol] = {float(p): float(q) for p, q in raw_depth.get("asks", []) if float(q) > 0}
                        self._sources[symbol] = "BINANCE_AGGTRADE_L2"
                    return
            except Exception:
                pass

            # 2. Fallback: Coinbase REST trades + L2 order book
            try:
                t_resp, d_resp = await asyncio.gather(
                    client.get(f"{COINBASE_REST}/products/{symbol}/trades", params={"limit": 200}),
                    client.get(f"{COINBASE_REST}/products/{symbol}/book", params={"level": 2}),
                )
                if t_resp.status_code == 200:
                    raw_trades = t_resp.json()
                    parsed: List[TradeTick] = []
                    for r in reversed(raw_trades):
                        ts = datetime.fromisoformat(r["time"].replace("Z", "+00:00")).timestamp()
                        # Coinbase `side` is maker side: maker sell => taker BUY; maker buy => taker SELL
                        aggressor = "BUY" if r.get("side") == "sell" else "SELL"
                        parsed.append(
                            TradeTick(
                                time_sec=ts,
                                price=float(r["price"]),
                                qty=float(r["size"]),
                                side=aggressor,
                            )
                        )
                    async with self._lock:
                        buf = self._trades[symbol]
                        buf.clear()
                        for t in parsed:
                            buf.append(t)
                        if d_resp.status_code == 200:
                            book = d_resp.json()
                            self._bids[symbol] = {float(row[0]): float(row[1]) for row in book.get("bids", [])[:50] if float(row[1]) > 0}
                            self._asks[symbol] = {float(row[0]): float(row[1]) for row in book.get("asks", [])[:50] if float(row[1]) > 0}
                        self._sources[symbol] = "COINBASE_MATCHES_L2"
            except Exception as exc:
                logger.warning("OrderFlow seed failed for %s: %s", symbol, exc)

    async def _run_coinbase_stream(self, symbol: str) -> None:
        """Maintain live Coinbase matches + level2_batch WebSocket for exact trades & liquidity."""
        sub_msg = {
            "type": "subscribe",
            "product_ids": [symbol],
            "channels": ["matches", "level2_batch"],
        }
        while True:
            try:
                async with websockets.connect(COINBASE_WS, ping_interval=20, ping_timeout=20, max_size=4 * 1024 * 1024) as ws:
                    await ws.send(json.dumps(sub_msg))
                    async for raw in ws:
                        data = json.loads(raw)
                        mtype = data.get("type")
                        if mtype in ("match", "last_match"):
                            price = float(data.get("price", 0))
                            size = float(data.get("size", 0))
                            if price <= 0 or size <= 0:
                                continue
                            ts_str = data.get("time")
                            ts = (
                                datetime.fromisoformat(ts_str.replace("Z", "+00:00")).timestamp()
                                if ts_str
                                else datetime.now(timezone.utc).timestamp()
                            )
                            aggressor = "BUY" if data.get("side") == "sell" else "SELL"
                            async with self._lock:
                                self._trades[symbol].append(
                                    TradeTick(time_sec=ts, price=price, qty=size, side=aggressor)
                                )
                                if symbol not in self._sources:
                                    self._sources[symbol] = "COINBASE_MATCHES_L2"
                        elif mtype == "snapshot":
                            async with self._lock:
                                self._bids[symbol] = {
                                    float(p): float(q) for p, q in data.get("bids", [])[:80] if float(q) > 0
                                }
                                self._asks[symbol] = {
                                    float(p): float(q) for p, q in data.get("asks", [])[:80] if float(q) > 0
                                }
                        elif mtype == "l2update":
                            changes = data.get("changes", [])
                            async with self._lock:
                                bids = self._bids[symbol]
                                asks = self._asks[symbol]
                                for side_s, p_str, q_str in changes:
                                    p_val = float(p_str)
                                    q_val = float(q_str)
                                    book = bids if side_s == "buy" else asks
                                    if q_val <= 0:
                                        book.pop(p_val, None)
                                    else:
                                        book[p_val] = q_val
                                # Keep book bounded in memory around top of book
                                if len(bids) > 150:
                                    top_b = sorted(bids.keys(), reverse=True)[:100]
                                    self._bids[symbol] = {k: bids[k] for k in top_b}
                                if len(asks) > 150:
                                    top_a = sorted(asks.keys())[:100]
                                    self._asks[symbol] = {k: asks[k] for k in top_a}
            except asyncio.CancelledError:
                break
            except Exception as exc:
                logger.debug("OrderFlow stream reconnecting for %s: %s", symbol, exc)
                await asyncio.sleep(3.0)

    async def refresh_l2_snapshot(self, symbol: str) -> None:
        """Optionally refresh L2 book via REST if stream has not populated bids/asks yet."""
        if self._bids.get(symbol) and self._asks.get(symbol):
            return
        inst = market_data_manager.get_instrument(symbol)
        if not inst or inst.asset_class != "crypto":
            return
        async with httpx.AsyncClient(timeout=6.0) as client:
            try:
                resp = await client.get(f"{COINBASE_REST}/products/{symbol}/book", params={"level": 2})
                if resp.status_code == 200:
                    book = resp.json()
                    async with self._lock:
                        self._bids[symbol] = {float(r[0]): float(r[1]) for r in book.get("bids", [])[:50] if float(r[1]) > 0}
                        self._asks[symbol] = {float(r[0]): float(r[1]) for r in book.get("asks", [])[:50] if float(r[1]) > 0}
            except Exception:
                pass

    async def get_footprint_and_liquidity(
        self,
        symbol: str,
        timeframe: str = "1m",
        step: Optional[float] = None,
        candle_limit: int = 12,
    ) -> Dict[str, Any]:
        sym = symbol.upper()
        inst = market_data_manager.get_instrument(sym)
        if not inst:
            return {"supported": False, "symbol": sym, "reason": "Instrument not found."}
        if inst.asset_class != "crypto":
            return {
                "supported": False,
                "symbol": sym,
                "asset_class": inst.asset_class,
                "exchange": inst.exchange,
                "reason": (
                    f"Exact tick-by-tick Buy/Sell Order Flow & Level-2 Liquidity is currently available for live Crypto feeds "
                    f"(Binance/Coinbase). {inst.exchange} ({inst.asset_class}) requires a paid broker Tick/L2 WebSocket feed."
                ),
                "candles": [],
                "order_book": {"bids": [], "asks": [], "bid_total": 0.0, "ask_total": 0.0, "imbalance_pct": 0.0},
            }

        await self.ensure_symbol_active(sym)
        await self.refresh_l2_snapshot(sym)

        tf_sec = TIMEFRAME_SECONDS.get(timeframe, 60)
        bucket_step = float(step) if (step and step > 0) else self.default_step(sym)

        async with self._lock:
            trades = list(self._trades.get(sym, []))
            raw_bids = dict(self._bids.get(sym, {}))
            raw_asks = dict(self._asks.get(sym, {}))
            source = self._sources.get(sym, "COINBASE_MATCHES_L2")

        # Group exact trades into footprint candles
        candle_map: Dict[int, Dict[str, Any]] = {}
        for t in trades:
            c_time = int(t.time_sec // tf_sec) * tf_sec
            c = candle_map.get(c_time)
            if c is None:
                c = {
                    "time": c_time,
                    "open": t.price,
                    "high": t.price,
                    "low": t.price,
                    "close": t.price,
                    "buy_vol": 0.0,
                    "sell_vol": 0.0,
                    "total_vol": 0.0,
                    "trades_count": 0,
                    "levels": defaultdict(lambda: {"buy_vol": 0.0, "sell_vol": 0.0}),
                }
                candle_map[c_time] = c
            c["high"] = max(c["high"], t.price)
            c["low"] = min(c["low"], t.price)
            c["close"] = t.price
            c["trades_count"] += 1
            c["total_vol"] += t.qty
            lvl = self._bucket_price(t.price, bucket_step)
            if t.side == "BUY":
                c["buy_vol"] += t.qty
                c["levels"][lvl]["buy_vol"] += t.qty
            else:
                c["sell_vol"] += t.qty
                c["levels"][lvl]["sell_vol"] += t.qty

        sorted_times = sorted(candle_map.keys())[-candle_limit:]
        footprint_candles: List[Dict[str, Any]] = []
        cvd = 0.0
        for ct in sorted_times:
            c = candle_map[ct]
            delta = c["buy_vol"] - c["sell_vol"]
            cvd += delta

            raw_lvls = c["levels"]
            lvl_prices = sorted(raw_lvls.keys(), reverse=True)
            poc_price = None
            poc_vol = -1.0
            levels_out: List[Dict[str, Any]] = []
            for p in lvl_prices:
                bv = round(raw_lvls[p]["buy_vol"], 5)
                sv = round(raw_lvls[p]["sell_vol"], 5)
                tv = round(bv + sv, 5)
                if tv > poc_vol:
                    poc_vol = tv
                    poc_price = p
                # Diagonal imbalance check (3:1 threshold)
                prev_lvl = self._bucket_price(p - bucket_step, bucket_step)
                next_lvl = self._bucket_price(p + bucket_step, bucket_step)
                diag_sell = raw_lvls[prev_lvl]["sell_vol"] if prev_lvl in raw_lvls else 0.0
                diag_buy = raw_lvls[next_lvl]["buy_vol"] if next_lvl in raw_lvls else 0.0
                buy_imb = bv > 0 and (diag_sell == 0 and bv > (c["total_vol"] * 0.08) or (diag_sell > 0 and bv >= 3.0 * diag_sell))
                sell_imb = sv > 0 and (diag_buy == 0 and sv > (c["total_vol"] * 0.08) or (diag_buy > 0 and sv >= 3.0 * diag_buy))
                levels_out.append(
                    {
                        "price": p,
                        "buy_vol": bv,
                        "sell_vol": sv,
                        "delta": round(bv - sv, 5),
                        "total_vol": tv,
                        "buy_imbalance": buy_imb,
                        "sell_imbalance": sell_imb,
                    }
                )

            footprint_candles.append(
                {
                    "time": c["time"],
                    "open": c["open"],
                    "high": c["high"],
                    "low": c["low"],
                    "close": c["close"],
                    "buy_vol": round(c["buy_vol"], 5),
                    "sell_vol": round(c["sell_vol"], 5),
                    "total_vol": round(c["total_vol"], 5),
                    "delta": round(delta, 5),
                    "cvd": round(cvd, 5),
                    "trades_count": c["trades_count"],
                    "poc_price": poc_price,
                    "levels": levels_out,
                }
            )

        # Format L2 order book liquidity (aggregate by bucket_step or raw top levels)
        top_bids = sorted(raw_bids.items(), key=lambda x: x[0], reverse=True)[:18]
        top_asks = sorted(raw_asks.items(), key=lambda x: x[0])[:18]
        avg_bid = (sum(q for _, q in top_bids) / len(top_bids)) if top_bids else 0.0
        avg_ask = (sum(q for _, q in top_asks) / len(top_asks)) if top_asks else 0.0
        bid_total = sum(q for _, q in top_bids)
        ask_total = sum(q for _, q in top_asks)
        denom = bid_total + ask_total
        imbalance_pct = round(((bid_total - ask_total) / denom) * 100.0, 2) if denom > 0 else 0.0

        return {
            "supported": True,
            "symbol": sym,
            "timeframe": timeframe,
            "step": bucket_step,
            "source": source,
            "trades_buffered": len(trades),
            "candles": footprint_candles,
            "order_book": {
                "bids": [
                    {
                        "price": p,
                        "size": round(q, 5),
                        "notional_usd": round(p * q, 2),
                        "is_wall": avg_bid > 0 and q >= avg_bid * 2.5,
                    }
                    for p, q in top_bids
                ],
                "asks": [
                    {
                        "price": p,
                        "size": round(q, 5),
                        "notional_usd": round(p * q, 2),
                        "is_wall": avg_ask > 0 and q >= avg_ask * 2.5,
                    }
                    for p, q in top_asks
                ],
                "bid_total": round(bid_total, 5),
                "ask_total": round(ask_total, 5),
                "imbalance_pct": imbalance_pct,
            },
        }


order_flow_service = OrderFlowService()
