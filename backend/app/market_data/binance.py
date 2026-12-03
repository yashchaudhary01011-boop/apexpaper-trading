import json
import logging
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

logger = logging.getLogger(__name__)

BINANCE_REST = "https://api.binance.com"
BINANCE_WS = "wss://stream.binance.com:9443/stream"

TIMEFRAME_MAP = {
    "1m": "1m",
    "5m": "5m",
    "15m": "15m",
    "1h": "1h",
    "4h": "4h",
    "1d": "1d",
}


class BinanceCryptoProvider(BaseMarketDataProvider):
    name = "binance"
    asset_class = "crypto"
    is_live = True

    def __init__(self) -> None:
        self._24h_cache: Dict[str, dict] = {}

    async def fetch_historical_candles(
        self, instrument: Instrument, timeframe: str, limit: int = 200
    ) -> List[NormalizedCandle]:
        interval = TIMEFRAME_MAP.get(timeframe, "1m")
        url = f"{BINANCE_REST}/api/v3/klines"
        params = {"symbol": instrument.provider_symbol, "interval": interval, "limit": limit}
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(url, params=params)
            resp.raise_for_status()
            rows = resp.json()

        candles: List[NormalizedCandle] = []
        for row in rows:
            candles.append(
                NormalizedCandle(
                    symbol=instrument.symbol,
                    timeframe=timeframe,
                    time=int(row[0] // 1000),
                    open=float(row[1]),
                    high=float(row[2]),
                    low=float(row[3]),
                    close=float(row[4]),
                    volume=float(row[5]),
                )
            )
        return candles

    async def fetch_initial_snapshots(self, instruments: List[Instrument]) -> Dict[str, NormalizedTick]:
        symbol_map = {inst.provider_symbol: inst for inst in instruments}
        url = f"{BINANCE_REST}/api/v3/ticker/24hr"
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(url)
            resp.raise_for_status()
            data = resp.json()

        now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
        snapshots: Dict[str, NormalizedTick] = {}
        for item in data:
            psym = item.get("symbol")
            if psym not in symbol_map:
                continue
            inst = symbol_map[psym]
            last_price = float(item.get("lastPrice", 0))
            bid = float(item.get("bidPrice", 0)) or last_price
            ask = float(item.get("askPrice", 0)) or last_price
            change_pct = float(item.get("priceChangePercent", 0))
            vol = float(item.get("quoteVolume", 0))
            high = float(item.get("highPrice", last_price))
            low = float(item.get("lowPrice", last_price))
            self._24h_cache[inst.symbol] = {
                "change_24h_pct": change_pct,
                "volume_24h": vol,
                "high_24h": high,
                "low_24h": low,
            }
            snapshots[inst.symbol] = NormalizedTick(
                symbol=inst.symbol,
                provider=self.name,
                price=last_price,
                bid=bid,
                ask=ask,
                volume_24h=vol,
                change_24h_pct=change_pct,
                high_24h=high,
                low_24h=low,
                timestamp_ms=now_ms,
                is_live=True,
            )
        return snapshots

    async def stream_ticks(self, instruments: List[Instrument]) -> AsyncIterator[NormalizedTick]:
        symbol_map = {inst.provider_symbol.lower(): inst for inst in instruments}
        streams = []
        for inst in instruments:
            s = inst.provider_symbol.lower()
            streams.append(f"{s}@bookTicker")
            streams.append(f"{s}@ticker")
        ws_url = f"{BINANCE_WS}?streams={'/'.join(streams)}"

        async with websockets.connect(ws_url, ping_interval=20, ping_timeout=20) as ws:
            async for raw in ws:
                msg = json.loads(raw)
                stream = msg.get("stream", "")
                data = msg.get("data", {})
                if not stream or not data:
                    continue

                psym = stream.split("@")[0].lower()
                inst = symbol_map.get(psym)
                if not inst:
                    continue

                now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)

                if stream.endswith("@ticker"):
                    price = float(data.get("c", 0))
                    if price <= 0:
                        continue
                    cache = {
                        "change_24h_pct": float(data.get("P", 0)),
                        "volume_24h": float(data.get("q", 0)),
                        "high_24h": float(data.get("h", price)),
                        "low_24h": float(data.get("l", price)),
                    }
                    self._24h_cache[inst.symbol] = cache
                    spread = price * 0.0001
                    yield NormalizedTick(
                        symbol=inst.symbol,
                        provider=self.name,
                        price=price,
                        bid=float(data.get("b") or (price - spread)),
                        ask=float(data.get("a") or (price + spread)),
                        volume_24h=cache["volume_24h"],
                        change_24h_pct=cache["change_24h_pct"],
                        high_24h=cache["high_24h"],
                        low_24h=cache["low_24h"],
                        timestamp_ms=int(data.get("E") or now_ms),
                        sequence_id=data.get("E"),
                        is_live=True,
                    )
                elif stream.endswith("@bookTicker"):
                    bid = float(data.get("b", 0))
                    ask = float(data.get("a", 0))
                    if bid <= 0 or ask <= 0:
                        continue
                    mid = (bid + ask) / 2.0
                    cache = self._24h_cache.get(inst.symbol, {})
                    yield NormalizedTick(
                        symbol=inst.symbol,
                        provider=self.name,
                        price=mid,
                        bid=bid,
                        ask=ask,
                        volume_24h=cache.get("volume_24h", 0.0),
                        change_24h_pct=cache.get("change_24h_pct", 0.0),
                        high_24h=cache.get("high_24h", mid),
                        low_24h=cache.get("low_24h", mid),
                        timestamp_ms=now_ms,
                        sequence_id=data.get("u"),
                        is_live=True,
                    )
