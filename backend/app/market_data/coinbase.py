import json
from datetime import datetime, timezone
from typing import AsyncIterator, Dict, List
import httpx
import websockets

from app.market_data.base import (
    BaseMarketDataProvider,
    Instrument,
    NormalizedCandle,
    NormalizedTick,
)

COINBASE_REST = "https://api.exchange.coinbase.com"
COINBASE_WS = "wss://ws-feed.exchange.coinbase.com"

GRANULARITY_MAP = {
    "1m": 60,
    "5m": 300,
    "15m": 900,
    "1h": 3600,
    "4h": 14400,  # Fallback to 3600 if unsupported
    "1d": 86400,
}


class CoinbaseCryptoProvider(BaseMarketDataProvider):
    name = "coinbase"
    asset_class = "crypto"
    is_live = True

    async def fetch_historical_candles(
        self, instrument: Instrument, timeframe: str, limit: int = 200
    ) -> List[NormalizedCandle]:
        granularity = GRANULARITY_MAP.get(timeframe, 60)
        if granularity == 14400:
            granularity = 3600
        url = f"{COINBASE_REST}/products/{instrument.symbol}/candles"
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(url, params={"granularity": granularity})
            resp.raise_for_status()
            rows = resp.json()

        # Coinbase returns [time, low, high, open, close, volume] newest first
        rows = sorted(rows, key=lambda r: r[0])[-limit:]
        return [
            NormalizedCandle(
                symbol=instrument.symbol,
                timeframe=timeframe,
                time=int(r[0]),
                open=float(r[3]),
                high=float(r[2]),
                low=float(r[1]),
                close=float(r[4]),
                volume=float(r[5]),
            )
            for r in rows
        ]

    async def fetch_initial_snapshots(self, instruments: List[Instrument]) -> Dict[str, NormalizedTick]:
        snapshots: Dict[str, NormalizedTick] = {}
        now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
        async with httpx.AsyncClient(timeout=10.0) as client:
            for inst in instruments:
                try:
                    resp = await client.get(f"{COINBASE_REST}/products/{inst.symbol}/ticker")
                    if resp.status_code != 200:
                        continue
                    data = resp.json()
                    price = float(data.get("price", 0))
                    bid = float(data.get("bid", price)) or price
                    ask = float(data.get("ask", price)) or price
                    vol = float(data.get("volume", 0))
                    snapshots[inst.symbol] = NormalizedTick(
                        symbol=inst.symbol,
                        provider=self.name,
                        price=price,
                        bid=bid,
                        ask=ask,
                        volume_24h=vol * price,
                        timestamp_ms=now_ms,
                        is_live=True,
                    )
                except Exception:
                    continue
        return snapshots

    async def stream_ticks(self, instruments: List[Instrument]) -> AsyncIterator[NormalizedTick]:
        import asyncio
        product_ids = [inst.symbol for inst in instruments]
        sub_msg = {
            "type": "subscribe",
            "product_ids": product_ids,
            "channels": ["ticker"],
        }
        try:
            async with websockets.connect(COINBASE_WS, ping_interval=20, ping_timeout=20) as ws:
                await ws.send(json.dumps(sub_msg))
                async for raw in ws:
                    data = json.loads(raw)
                    if data.get("type") != "ticker":
                        continue
                    sym = data.get("product_id")
                    price = float(data.get("price", 0))
                    if not sym or price <= 0:
                        continue
                    bid = float(data.get("best_bid") or price)
                    ask = float(data.get("best_ask") or price)
                    open_24h = float(data.get("open_24h") or price)
                    change_pct = ((price - open_24h) / open_24h * 100.0) if open_24h > 0 else 0.0
                    now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
                    yield NormalizedTick(
                        symbol=sym,
                        provider=self.name,
                        price=price,
                        bid=bid,
                        ask=ask,
                        volume_24h=float(data.get("volume_24h") or 0) * price,
                        change_24h_pct=change_pct,
                        high_24h=float(data.get("high_24h") or price),
                        low_24h=float(data.get("low_24h") or price),
                        timestamp_ms=now_ms,
                        sequence_id=data.get("sequence"),
                        is_live=True,
                    )
        except Exception:
            # Cloud-safe REST polling fallback for up to 30s before reconnecting WS
            for _ in range(10):
                snaps = await self.fetch_initial_snapshots(instruments)
                if not snaps:
                    raise
                for t in snaps.values():
                    yield t
                await asyncio.sleep(3.0)
            raise
