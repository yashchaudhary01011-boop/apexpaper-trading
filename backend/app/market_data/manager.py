import asyncio
import logging
from datetime import datetime, timezone
from typing import Awaitable, Callable, Dict, List, Optional

from app.core.config import get_settings
from app.market_data.base import (
    BaseMarketDataProvider,
    Instrument,
    NormalizedCandle,
    NormalizedTick,
    ProviderHealth,
)
from app.market_data.binance import BinanceCryptoProvider
from app.market_data.coinbase import CoinbaseCryptoProvider
from app.market_data.simulated_fallback import SimulatedFallbackProvider
from app.market_data.yahoo_multi_asset import YahooMultiAssetProvider

logger = logging.getLogger(__name__)
settings = get_settings()

TIMEFRAME_SECONDS = {
    "1m": 60,
    "5m": 300,
    "15m": 900,
    "1h": 3600,
    "4h": 14400,
    "1d": 86400,
}

DEFAULT_INSTRUMENTS: List[Instrument] = [
    # Crypto (24/7 Live WebSocket)
    Instrument("BTC-USD", "BTC", "USD", "crypto", "BINANCE", "BTCUSDT", 0.01, 0.0001, 2, 4, "Bitcoin", 1.0, "24/7"),
    Instrument("ETH-USD", "ETH", "USD", "crypto", "BINANCE", "ETHUSDT", 0.01, 0.001, 2, 3, "Ethereum", 1.0, "24/7"),
    Instrument("SOL-USD", "SOL", "USD", "crypto", "BINANCE", "SOLUSDT", 0.01, 0.01, 2, 2, "Solana", 1.0, "24/7"),
    Instrument("BNB-USD", "BNB", "USD", "crypto", "BINANCE", "BNBUSDT", 0.01, 0.01, 2, 2, "BNB", 1.0, "24/7"),
    Instrument("XRP-USD", "XRP", "USD", "crypto", "BINANCE", "XRPUSDT", 0.0001, 1.0, 4, 1, "Ripple", 1.0, "24/7"),
    Instrument("ADA-USD", "ADA", "USD", "crypto", "BINANCE", "ADAUSDT", 0.0001, 1.0, 4, 1, "Cardano", 1.0, "24/7"),
    Instrument("DOGE-USD", "DOGE", "USD", "crypto", "BINANCE", "DOGEUSDT", 0.00001, 1.0, 5, 0, "Dogecoin", 1.0, "24/7"),
    Instrument("AVAX-USD", "AVAX", "USD", "crypto", "BINANCE", "AVAXUSDT", 0.01, 0.1, 2, 2, "Avalanche", 1.0, "24/7"),
    Instrument("LINK-USD", "LINK", "USD", "crypto", "BINANCE", "LINKUSDT", 0.001, 0.1, 3, 2, "Chainlink", 1.0, "24/7"),
    Instrument("DOT-USD", "DOT", "USD", "crypto", "BINANCE", "DOTUSDT", 0.001, 0.1, 3, 2, "Polkadot", 1.0, "24/7"),

    # Indian Equities & Indices (NSE / BSE)
    Instrument("RELIANCE.NS", "RELIANCE", "INR", "equity", "NSE", "RELIANCE.NS", 0.05, 1.0, 2, 0, "Reliance Industries", 1.0, "09:15-15:30 IST"),
    Instrument("TCS.NS", "TCS", "INR", "equity", "NSE", "TCS.NS", 0.05, 1.0, 2, 0, "Tata Consultancy Services", 1.0, "09:15-15:30 IST"),
    Instrument("HDFCBANK.NS", "HDFCBANK", "INR", "equity", "NSE", "HDFCBANK.NS", 0.05, 1.0, 2, 0, "HDFC Bank", 1.0, "09:15-15:30 IST"),
    Instrument("INFY.NS", "INFY", "INR", "equity", "NSE", "INFY.NS", 0.05, 1.0, 2, 0, "Infosys", 1.0, "09:15-15:30 IST"),
    Instrument("ICICIBANK.NS", "ICICIBANK", "INR", "equity", "NSE", "ICICIBANK.NS", 0.05, 1.0, 2, 0, "ICICI Bank", 1.0, "09:15-15:30 IST"),
    Instrument("NIFTY50", "NIFTY", "INR", "equity", "NSE", "^NSEI", 0.05, 1.0, 2, 0, "Nifty 50 Index", 1.0, "09:15-15:30 IST"),
    Instrument("BANKNIFTY", "BANKNIFTY", "INR", "equity", "NSE", "^NSEBANK", 0.05, 1.0, 2, 0, "Nifty Bank Index", 1.0, "09:15-15:30 IST"),
    Instrument("SENSEX", "SENSEX", "INR", "equity", "BSE", "^BSESN", 0.05, 1.0, 2, 0, "BSE Sensex Index", 1.0, "09:15-15:30 IST"),

    # Indian MCX Futures (INR)
    Instrument("GOLD-MCX", "GOLD", "INR", "futures", "MCX", "GC=F", 1.0, 1.0, 2, 0, "MCX Gold Futures (10g INR)", 1.0, "09:00-23:30 IST"),
    Instrument("GOLDM-MCX", "GOLDM", "INR", "futures", "MCX", "GC=F", 1.0, 1.0, 2, 0, "MCX Gold Mini Futures (10g INR)", 1.0, "09:00-23:30 IST"),
    Instrument("SILVER-MCX", "SILVER", "INR", "futures", "MCX", "SI=F", 1.0, 1.0, 2, 0, "MCX Silver Futures (1kg INR)", 1.0, "09:00-23:30 IST"),
    Instrument("SILVERM-MCX", "SILVERM", "INR", "futures", "MCX", "SI=F", 1.0, 1.0, 2, 0, "MCX Silver Mini Futures (1kg INR)", 1.0, "09:00-23:30 IST"),
    Instrument("CRUDEOIL-MCX", "CRUDEOIL", "INR", "futures", "MCX", "CL=F", 1.0, 1.0, 2, 0, "MCX Crude Oil Futures (INR)", 1.0, "09:00-23:30 IST"),
    Instrument("NATURALGAS-MCX", "NATGAS", "INR", "futures", "MCX", "NG=F", 0.1, 1.0, 2, 0, "MCX Natural Gas Futures (INR)", 1.0, "09:00-23:30 IST"),
    Instrument("COPPER-MCX", "COPPER", "INR", "futures", "MCX", "HG=F", 0.05, 1.0, 2, 0, "MCX Copper Futures (1kg INR)", 1.0, "09:00-23:30 IST"),
    Instrument("ALUMINIUM-MCX", "ALUMINIUM", "INR", "futures", "MCX", "ALI=F", 0.05, 1.0, 2, 0, "MCX Aluminium Futures (1kg INR)", 1.0, "09:00-23:30 IST"),

    # Global Commodity Futures Benchmarks (USD)
    Instrument("MCX-GOLD", "GOLD", "USD", "futures", "MCX", "GC=F", 0.1, 1.0, 2, 2, "Gold Futures (USD Benchmark)", 1.0, "09:00-23:30 IST"),
    Instrument("MCX-SILVER", "SILVER", "USD", "futures", "MCX", "SI=F", 0.01, 1.0, 3, 2, "Silver Futures (USD Benchmark)", 1.0, "09:00-23:30 IST"),
    Instrument("MCX-CRUDE", "CRUDEOIL", "USD", "futures", "MCX", "CL=F", 0.01, 1.0, 2, 2, "Crude Oil WTI Futures (USD)", 1.0, "09:00-23:30 IST"),
    Instrument("MCX-NATGAS", "NATGAS", "USD", "futures", "MCX", "NG=F", 0.001, 1.0, 3, 1, "Natural Gas Futures (USD)", 1.0, "09:00-23:30 IST"),
    Instrument("MCX-COPPER", "COPPER", "USD", "futures", "MCX", "HG=F", 0.001, 1.0, 3, 1, "Copper Futures (USD)", 1.0, "09:00-23:30 IST"),

    # Forex (24/5)
    Instrument("EUR-USD", "EUR", "USD", "forex", "FX", "EURUSD=X", 0.00001, 100.0, 5, 0, "Euro / US Dollar", 1.0, "24/5"),
    Instrument("GBP-USD", "GBP", "USD", "forex", "FX", "GBPUSD=X", 0.00001, 100.0, 5, 0, "British Pound / US Dollar", 1.0, "24/5"),
    Instrument("USD-JPY", "USD", "JPY", "forex", "FX", "USDJPY=X", 0.001, 100.0, 3, 0, "US Dollar / Japanese Yen", 1.0, "24/5"),
    Instrument("USD-INR", "USD", "INR", "forex", "FX", "USDINR=X", 0.0001, 100.0, 4, 0, "US Dollar / Indian Rupee", 1.0, "24/5"),
    Instrument("AUD-USD", "AUD", "USD", "forex", "FX", "AUDUSD=X", 0.00001, 100.0, 5, 0, "Australian Dollar / US Dollar", 1.0, "24/5"),
]

TickCallback = Callable[[NormalizedTick], Awaitable[None]]


class MarketDataManager:
    """Orchestrates market data providers, candle aggregation, stale detection, and broadcasting."""

    def __init__(self) -> None:
        self.instruments: Dict[str, Instrument] = {i.symbol: i for i in DEFAULT_INSTRUMENTS}
        self.latest_ticks: Dict[str, NormalizedTick] = {}
        self._last_seq: Dict[str, int] = {}
        self._candle_cache: Dict[str, List[NormalizedCandle]] = {}
        self._callbacks: List[TickCallback] = []

        self._providers: List[BaseMarketDataProvider] = [
            BinanceCryptoProvider(),
            CoinbaseCryptoProvider(),
        ]
        if settings.ENABLE_SIMULATED_FALLBACK:
            self._providers.append(SimulatedFallbackProvider())

        self._multi_asset_provider = YahooMultiAssetProvider()
        self._active_provider: BaseMarketDataProvider = self._providers[0]
        self._connected = False
        self._last_tick_ms: Optional[int] = None
        self._last_error: Optional[str] = None
        self._reconnect_attempts = 0
        self._running = False
        self._task: Optional[asyncio.Task] = None
        self._multi_task: Optional[asyncio.Task] = None

    def register_tick_callback(self, cb: TickCallback) -> None:
        self._callbacks.append(cb)

    def get_instruments(self) -> List[Instrument]:
        return list(self.instruments.values())

    def get_instrument(self, symbol: str) -> Optional[Instrument]:
        return self.instruments.get(symbol.upper())

    def get_latest_tick(self, symbol: str) -> Optional[NormalizedTick]:
        return self.latest_ticks.get(symbol.upper())

    def set_mcx_premium_pct(self, pct: float) -> None:
        self._multi_asset_provider.mcx_premium_pct = pct
        # Clear cached MCX INR candles so chart reloads with updated premium
        for key in list(self._candle_cache.keys()):
            sym = key.split(":")[0]
            inst = self.get_instrument(sym)
            if inst and inst.exchange == "MCX" and inst.quote_asset == "INR":
                self._candle_cache.pop(key, None)

    def get_fx_rate_to_usd(self, quote_currency: str) -> float:
        """Convert 1 unit of quote_currency into USD."""
        qc = quote_currency.upper()
        if qc == "USD":
            return 1.0
        if qc == "INR":
            t = self.get_latest_tick("USD-INR")
            rate = t.price if t and t.price > 0 else 84.55
            return 1.0 / rate
        if qc == "JPY":
            t = self.get_latest_tick("USD-JPY")
            rate = t.price if t and t.price > 0 else 150.4
            return 1.0 / rate
        return 1.0

    def is_data_fresh(self, symbol: str, stale_threshold_ms: Optional[int] = None) -> tuple[bool, int]:
        tick = self.get_latest_tick(symbol)
        if not tick:
            return False, -1
        now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
        age_ms = max(0, now_ms - tick.timestamp_ms)
        threshold = stale_threshold_ms or settings.MARKET_STALE_THRESHOLD_MS
        return age_ms <= threshold, age_ms

    def health(self) -> ProviderHealth:
        now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
        is_stale = (
            self._last_tick_ms is None
            or (now_ms - self._last_tick_ms) > settings.MARKET_STALE_THRESHOLD_MS
        )
        return ProviderHealth(
            provider_name=self._active_provider.name,
            connected=self._connected and not is_stale,
            is_live_market_data=self._active_provider.is_live,
            last_tick_ms=self._last_tick_ms,
            last_error=self._last_error,
            reconnect_attempts=self._reconnect_attempts,
        )

    async def get_candles(
        self, symbol: str, timeframe: str = "1m", limit: int = 200
    ) -> List[NormalizedCandle]:
        inst = self.get_instrument(symbol)
        if not inst:
            return []
        cache_key = f"{inst.symbol}:{timeframe}"
        if cache_key in self._candle_cache and len(self._candle_cache[cache_key]) >= 10:
            return self._candle_cache[cache_key][-limit:]

        if inst.asset_class != "crypto":
            try:
                candles = await self._multi_asset_provider.fetch_historical_candles(inst, timeframe, limit)
                if candles:
                    self._candle_cache[cache_key] = candles
                    return candles[-limit:]
            except Exception as exc:
                logger.warning("Multi-asset candle fetch failed for %s: %s", inst.symbol, exc)
            # Fallback candles if Yahoo is unreachable
            if settings.ENABLE_SIMULATED_FALLBACK:
                fb = SimulatedFallbackProvider()
                t = self.get_latest_tick(inst.symbol)
                if t:
                    fb._prices[inst.symbol] = t.price
                candles = await fb.fetch_historical_candles(inst, timeframe, limit)
                self._candle_cache[cache_key] = candles
                return candles[-limit:]
            return []

        for provider in [self._active_provider] + self._providers:
            try:
                candles = await provider.fetch_historical_candles(inst, timeframe, limit)
                if candles:
                    self._candle_cache[cache_key] = candles
                    return candles[-limit:]
            except Exception as exc:
                logger.warning("Failed fetching candles from %s: %s", provider.name, exc)
        return []

    async def _process_tick(self, tick: NormalizedTick) -> None:
        if tick.sequence_id is not None:
            prev_seq = self._last_seq.get(tick.symbol)
            if prev_seq is not None and tick.sequence_id < prev_seq:
                return
            self._last_seq[tick.symbol] = tick.sequence_id

        self.latest_ticks[tick.symbol] = tick
        self._last_tick_ms = tick.timestamp_ms
        self._update_cached_candles(tick)

        for cb in list(self._callbacks):
            try:
                await cb(tick)
            except Exception as exc:
                logger.error("Tick callback error: %s", exc)

    def _update_cached_candles(self, tick: NormalizedTick) -> None:
        ts_sec = tick.timestamp_ms // 1000
        for tf, step in TIMEFRAME_SECONDS.items():
            cache_key = f"{tick.symbol}:{tf}"
            candles = self._candle_cache.get(cache_key)
            if not candles:
                continue
            bucket = ts_sec - (ts_sec % step)
            last = candles[-1]
            if last.time == bucket:
                last.high = max(last.high, tick.price)
                last.low = min(last.low, tick.price)
                last.close = tick.price
            elif bucket > last.time:
                candles.append(
                    NormalizedCandle(
                        symbol=tick.symbol,
                        timeframe=tf,
                        time=bucket,
                        open=tick.price,
                        high=tick.price,
                        low=tick.price,
                        close=tick.price,
                        volume=0.0,
                    )
                )
                if len(candles) > 500:
                    del candles[0]

    async def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._task = asyncio.create_task(self._run_loop())
        self._multi_task = asyncio.create_task(self._run_multi_asset_loop())

    async def stop(self) -> None:
        self._running = False
        for t in (self._task, self._multi_task):
            if t:
                t.cancel()
                try:
                    await t
                except asyncio.CancelledError:
                    pass

    async def _run_multi_asset_loop(self) -> None:
        multi_insts = [i for i in self.get_instruments() if i.asset_class != "crypto"]
        if not multi_insts:
            return
        while self._running:
            try:
                async for tick in self._multi_asset_provider.stream_ticks(multi_insts):
                    if not self._running:
                        break
                    await self._process_tick(tick)
            except asyncio.CancelledError:
                break
            except Exception as exc:
                logger.warning("Multi-asset stream error: %s", exc)
                await asyncio.sleep(5.0)

    async def _run_loop(self) -> None:
        inst_list = [i for i in self.get_instruments() if i.asset_class == "crypto"]
        provider_idx = 0
        backoff = 1.0

        while self._running:
            provider = self._providers[provider_idx]
            self._active_provider = provider
            try:
                logger.info("Connecting crypto market data provider: %s", provider.name)
                if isinstance(provider, SimulatedFallbackProvider):
                    for sym, prev_tick in self.latest_ticks.items():
                        if prev_tick.price > 0 and sym in provider._prices:
                            provider._prices[sym] = prev_tick.price
                snapshots = await provider.fetch_initial_snapshots(inst_list)
                for tick in snapshots.values():
                    await self._process_tick(tick)

                self._connected = True
                self._last_error = None
                self._reconnect_attempts = 0
                backoff = 1.0

                async for tick in provider.stream_ticks(inst_list):
                    if not self._running:
                        break
                    await self._process_tick(tick)

            except asyncio.CancelledError:
                break
            except Exception as exc:
                self._connected = False
                self._last_error = f"{provider.name}: {exc}"
                self._reconnect_attempts += 1
                logger.warning("Market stream error (%s): %s", provider.name, exc)

                provider_idx = (provider_idx + 1) % len(self._providers)
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2, 15.0)


market_data_manager = MarketDataManager()
