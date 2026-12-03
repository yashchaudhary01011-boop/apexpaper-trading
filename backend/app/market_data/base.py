from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import AsyncIterator, Dict, List, Optional


@dataclass(frozen=True)
class Instrument:
    symbol: str  # Unified format e.g. "BTC-USD"
    base_asset: str
    quote_asset: str
    asset_class: str  # "crypto" | "equity" | "forex" | "futures"
    exchange: str
    provider_symbol: str  # Provider-specific e.g. "BTCUSDT"
    tick_size: float = 0.01
    lot_size: float = 0.0001
    price_precision: int = 2
    qty_precision: int = 4
    name: str = ""
    lot_multiplier: float = 1.0
    market_hours: str = "24/7"


@dataclass
class NormalizedTick:
    symbol: str
    provider: str
    price: float
    bid: float
    ask: float
    volume_24h: float = 0.0
    change_24h_pct: float = 0.0
    high_24h: float = 0.0
    low_24h: float = 0.0
    timestamp_ms: int = field(default_factory=lambda: int(datetime.now(timezone.utc).timestamp() * 1000))
    sequence_id: Optional[int] = None
    is_live: bool = True
    feed_status: str = "LIVE"  # LIVE | DELAYED | DERIVED | STALE | DISCONNECTED | MARKET CLOSED | NOT CONFIGURED
    source_note: str = ""


@dataclass
class NormalizedCandle:
    symbol: str
    timeframe: str
    time: int  # Unix timestamp in seconds (required by lightweight-charts)
    open: float
    high: float
    low: float
    close: float
    volume: float


@dataclass
class ProviderHealth:
    provider_name: str
    connected: bool
    is_live_market_data: bool
    last_tick_ms: Optional[int]
    last_error: Optional[str] = None
    reconnect_attempts: int = 0


class BaseMarketDataProvider(ABC):
    """Modular Market Data Provider interface.

    All market providers (Crypto, NSE/BSE/MCX, Forex, US Equities) implement this
    interface and emit NormalizedTick / NormalizedCandle objects.
    """

    name: str = "base"
    asset_class: str = "crypto"
    is_live: bool = True

    @abstractmethod
    async def fetch_historical_candles(
        self, instrument: Instrument, timeframe: str, limit: int = 200
    ) -> List[NormalizedCandle]:
        raise NotImplementedError

    @abstractmethod
    async def fetch_initial_snapshots(self, instruments: List[Instrument]) -> Dict[str, NormalizedTick]:
        raise NotImplementedError

    @abstractmethod
    async def stream_ticks(self, instruments: List[Instrument]) -> AsyncIterator[NormalizedTick]:
        raise NotImplementedError
