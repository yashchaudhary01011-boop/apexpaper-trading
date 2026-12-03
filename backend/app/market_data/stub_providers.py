"""Modular adapter stubs for future non-crypto asset classes.

These demonstrate how NSE/BSE/MCX, Forex, and US Equities plug into the
BaseMarketDataProvider interface without modifying the execution engine or UI.
"""
from typing import AsyncIterator, Dict, List
from app.market_data.base import (
    BaseMarketDataProvider,
    Instrument,
    NormalizedCandle,
    NormalizedTick,
)


class IndianEquitiesProvider(BaseMarketDataProvider):
    """Stub adapter for NSE / BSE / MCX feeds (e.g. Kite Connect / Upstox / TrueData)."""

    name = "indian_equities_stub"
    asset_class = "equity"
    is_live = False

    async def fetch_historical_candles(
        self, instrument: Instrument, timeframe: str, limit: int = 200
    ) -> List[NormalizedCandle]:
        raise NotImplementedError("Connect an authorized NSE/BSE/MCX data feed adapter.")

    async def fetch_initial_snapshots(self, instruments: List[Instrument]) -> Dict[str, NormalizedTick]:
        return {}

    async def stream_ticks(self, instruments: List[Instrument]) -> AsyncIterator[NormalizedTick]:
        raise NotImplementedError("NSE/BSE/MCX streaming requires external broker/vendor credentials.")
        yield  # pragma: no cover


class ForexProvider(BaseMarketDataProvider):
    """Stub adapter for FX feeds (e.g. OANDA / Polygon / TwelveData)."""

    name = "forex_stub"
    asset_class = "forex"
    is_live = False

    async def fetch_historical_candles(
        self, instrument: Instrument, timeframe: str, limit: int = 200
    ) -> List[NormalizedCandle]:
        raise NotImplementedError("Connect an FX data feed adapter.")

    async def fetch_initial_snapshots(self, instruments: List[Instrument]) -> Dict[str, NormalizedTick]:
        return {}

    async def stream_ticks(self, instruments: List[Instrument]) -> AsyncIterator[NormalizedTick]:
        raise NotImplementedError("FX streaming requires provider configuration.")
        yield  # pragma: no cover
