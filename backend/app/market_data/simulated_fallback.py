import asyncio
import random
from datetime import datetime, timezone
from typing import AsyncIterator, Dict, List

from app.market_data.base import (
    BaseMarketDataProvider,
    Instrument,
    NormalizedCandle,
    NormalizedTick,
)

BASE_PRICES = {
    "BTC-USD": 96500.0,
    "ETH-USD": 3620.0,
    "SOL-USD": 238.5,
    "BNB-USD": 652.0,
    "XRP-USD": 2.42,
    "ADA-USD": 1.08,
    "DOGE-USD": 0.41,
    "AVAX-USD": 44.8,
    "LINK-USD": 24.5,
    "DOT-USD": 9.15,
}

TIMEFRAME_SECONDS = {
    "1m": 60,
    "5m": 300,
    "15m": 900,
    "1h": 3600,
    "4h": 14400,
    "1d": 86400,
}


class SimulatedFallbackProvider(BaseMarketDataProvider):
    """Offline fallback feed used ONLY when live external feeds are unreachable.

    Always sets is_live=False so the UI clearly warns the user.
    """

    name = "simulated_fallback"
    asset_class = "crypto"
    is_live = False

    def __init__(self) -> None:
        self._prices: Dict[str, float] = dict(BASE_PRICES)

    async def fetch_historical_candles(
        self, instrument: Instrument, timeframe: str, limit: int = 200
    ) -> List[NormalizedCandle]:
        step = TIMEFRAME_SECONDS.get(timeframe, 60)
        now = int(datetime.now(timezone.utc).timestamp())
        aligned_now = now - (now % step)
        price = self._prices.get(instrument.symbol, 100.0)

        candles: List[NormalizedCandle] = []
        cur = price * 0.985
        for i in range(limit, 0, -1):
            t = aligned_now - i * step
            drift = random.gauss(0.0001, 0.0025)
            o = cur
            c = max(o * (1 + drift), 0.0001)
            h = max(o, c) * (1 + abs(random.gauss(0, 0.0012)))
            l = min(o, c) * (1 - abs(random.gauss(0, 0.0012)))
            candles.append(
                NormalizedCandle(
                    symbol=instrument.symbol,
                    timeframe=timeframe,
                    time=t,
                    open=round(o, instrument.price_precision),
                    high=round(h, instrument.price_precision),
                    low=round(l, instrument.price_precision),
                    close=round(c, instrument.price_precision),
                    volume=round(random.uniform(50, 500), 2),
                )
            )
            cur = c
        self._prices[instrument.symbol] = cur
        return candles

    async def fetch_initial_snapshots(self, instruments: List[Instrument]) -> Dict[str, NormalizedTick]:
        now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
        snaps: Dict[str, NormalizedTick] = {}
        for inst in instruments:
            p = self._prices.get(inst.symbol, 100.0)
            spread = p * 0.0002
            snaps[inst.symbol] = NormalizedTick(
                symbol=inst.symbol,
                provider=self.name,
                price=p,
                bid=p - spread,
                ask=p + spread,
                volume_24h=150_000_000.0,
                change_24h_pct=1.25,
                high_24h=p * 1.02,
                low_24h=p * 0.98,
                timestamp_ms=now_ms,
                is_live=False,
                feed_status="STALE",
                source_note="Offline simulated fallback (live feeds unreachable)",
            )
        return snaps

    async def stream_ticks(self, instruments: List[Instrument]) -> AsyncIterator[NormalizedTick]:
        started = asyncio.get_running_loop().time()
        while (asyncio.get_running_loop().time() - started) < 25.0:
            await asyncio.sleep(0.5)
            now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
            for inst in instruments:
                p = self._prices.get(inst.symbol, 100.0)
                p = max(p * (1 + random.gauss(0, 0.0004)), 0.0001)
                self._prices[inst.symbol] = p
                spread = p * 0.0002
                yield NormalizedTick(
                    symbol=inst.symbol,
                    provider=self.name,
                    price=round(p, inst.price_precision),
                    bid=round(p - spread, inst.price_precision),
                    ask=round(p + spread, inst.price_precision),
                    volume_24h=150_000_000.0,
                    change_24h_pct=1.25,
                    high_24h=round(p * 1.02, inst.price_precision),
                    low_24h=round(p * 0.98, inst.price_precision),
                    timestamp_ms=now_ms,
                    is_live=False,
                    feed_status="STALE",
                    source_note="Offline simulated fallback (live feeds unreachable)",
                )
        raise TimeoutError("Simulated fallback window elapsed; retrying live market-data providers")
