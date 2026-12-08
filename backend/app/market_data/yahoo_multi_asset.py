import asyncio
import logging
from datetime import datetime, timedelta, timezone
from typing import AsyncIterator, Dict, List
import httpx

from app.market_data.base import (
    BaseMarketDataProvider,
    Instrument,
    NormalizedCandle,
    NormalizedTick,
)

logger = logging.getLogger(__name__)

YAHOO_HOSTS = [
    "https://query1.finance.yahoo.com/v8/finance/chart",
    "https://query2.finance.yahoo.com/v8/finance/chart",
]
FX_API_URL = "https://open.er-api.com/v6/latest/USD"
TV_INDIA_SCAN = "https://scanner.tradingview.com/india/scan"
TV_FUTURES_SCAN = "https://scanner.tradingview.com/futures/scan"

TV_TICKER_MAP = {
    "RELIANCE.NS": "NSE:RELIANCE",
    "TCS.NS": "NSE:TCS",
    "HDFCBANK.NS": "NSE:HDFCBANK",
    "INFY.NS": "NSE:INFY",
    "ICICIBANK.NS": "NSE:ICICIBANK",
    "NIFTY50": "NSE:NIFTY",
    "BANKNIFTY": "NSE:BANKNIFTY",
    "SENSEX": "BSE:SENSEX",
    "GC=F": "COMEX:GC1!",
    "SI=F": "COMEX:SI1!",
    "CL=F": "NYMEX:CL1!",
    "NG=F": "NYMEX:NG1!",
    "HG=F": "COMEX:HG1!",
    "ALI=F": "COMEX:ALI1!",
}
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126.0.0.0 Safari/537.36",
    "Accept": "application/json",
}

TF_TO_YAHOO = {
    "1m": ("1m", "1d"),
    "5m": ("5m", "5d"),
    "15m": ("15m", "5d"),
    "1h": ("1h", "1mo"),
    "4h": ("1h", "3mo"),
    "1d": ("1d", "1y"),
}

FALLBACK_MULTI_ASSET_PRICES = {
    "RELIANCE.NS": 1310.0,
    "TCS.NS": 4180.0,
    "HDFCBANK.NS": 1765.0,
    "INFY.NS": 1890.0,
    "ICICIBANK.NS": 1295.0,
    "NIFTY50": 24350.0,
    "BANKNIFTY": 52100.0,
    "SENSEX": 80200.0,
    "MCX-GOLD": 2655.0,
    "MCX-SILVER": 31.2,
    "MCX-CRUDE": 69.5,
    "MCX-NATGAS": 3.18,
    "MCX-COPPER": 4.15,
    "GOLD-MCX": 76500.0,
    "GOLDM-MCX": 76500.0,
    "SILVER-MCX": 88500.0,
    "SILVERM-MCX": 88500.0,
    "CRUDEOIL-MCX": 5880.0,
    "NATURALGAS-MCX": 268.0,
    "COPPER-MCX": 815.0,
    "ALUMINIUM-MCX": 238.0,
    "EUR-USD": 1.056,
    "GBP-USD": 1.268,
    "USD-JPY": 150.4,
    "USD-INR": 84.55,
    "AUD-USD": 0.651,
}

MCX_INR_UNIT_FACTORS = {
    "GOLD-MCX": 10.0 / 31.1034768,      # USD/oz -> INR/10g
    "GOLDM-MCX": 10.0 / 31.1034768,     # USD/oz -> INR/10g
    "SILVER-MCX": 1000.0 / 31.1034768,  # USD/oz -> INR/1kg
    "SILVERM-MCX": 1000.0 / 31.1034768, # USD/oz -> INR/1kg
    "CRUDEOIL-MCX": 1.0,                # USD/bbl -> INR/bbl
    "NATURALGAS-MCX": 1.0,              # USD/mmBtu -> INR/mmBtu
    "COPPER-MCX": 2.20462,              # USD/lb -> INR/kg
    "ALUMINIUM-MCX": 0.001,             # USD/mt -> INR/kg
}


class YahooMultiAssetProvider(BaseMarketDataProvider):
    """Market data adapter for NSE/BSE equities & indices, Indian MCX futures, and Forex."""

    name = "yahoo_multi_asset"
    asset_class = "multi"
    is_live = True

    def __init__(self) -> None:
        self._last_prices: Dict[str, float] = dict(FALLBACK_MULTI_ASSET_PRICES)
        self._last_ticks: Dict[str, NormalizedTick] = {}
        self._usdinr_rate: float = 84.55
        self.mcx_premium_pct: float = 15.3
        self._host_idx = 0

    def _determine_feed_status(self, instrument: Instrument) -> tuple[str, str]:
        ist_now = datetime.now(timezone.utc) + timedelta(hours=5, minutes=30)
        wd = ist_now.weekday()  # 0=Mon .. 6=Sun
        mins = ist_now.hour * 60 + ist_now.minute

        if instrument.exchange == "MCX" and instrument.quote_asset == "INR":
            return (
                "DERIVED",
                "Derived from international futures + USD/INR + MCX domestic premium",
            )
        if instrument.exchange in ("NSE", "BSE"):
            is_open = wd < 5 and (9 * 60 + 15) <= mins <= (15 * 60 + 30)
            if not is_open:
                return ("MARKET CLOSED", "NSE/BSE closed (09:15-15:30 IST); last close via Yahoo")
            return ("DELAYED", "Polled via Yahoo Finance (delayed/non-exchange feed)")
        if instrument.asset_class == "forex":
            if wd >= 5:
                return ("MARKET CLOSED", "Forex weekend close; last quote via FX feed")
            return ("DELAYED", "Polled via FX / Yahoo Finance feed")
        return ("DELAYED", "Polled via Yahoo Finance")

    def _quote_multiplier(self, instrument: Instrument) -> float:
        if instrument.exchange == "MCX" and instrument.quote_asset == "INR":
            return (
                self._usdinr_rate
                * MCX_INR_UNIT_FACTORS.get(instrument.symbol, 1.0)
                * (1.0 + self.mcx_premium_pct / 100.0)
            )
        return 1.0

    async def _fetch_chart_payload(
        self, client: httpx.AsyncClient, provider_symbol: str, interval: str, range_str: str
    ) -> dict:
        last_exc: Exception | None = None
        for i in range(len(YAHOO_HOSTS)):
            base = YAHOO_HOSTS[(self._host_idx + i) % len(YAHOO_HOSTS)]
            url = f"{base}/{provider_symbol}"
            try:
                resp = await client.get(
                    url,
                    params={"interval": interval, "range": range_str},
                    headers=HEADERS,
                )
                if resp.status_code == 429:
                    self._host_idx = (self._host_idx + 1) % len(YAHOO_HOSTS)
                    continue
                resp.raise_for_status()
                return resp.json()
            except Exception as exc:
                last_exc = exc
        raise last_exc or RuntimeError("Yahoo chart fetch failed")

    async def _fetch_fx_rates(self, client: httpx.AsyncClient) -> Dict[str, float]:
        """Fetch live FX rates from open.er-api.com (cloud-friendly, 1 request for all FX pairs)."""
        try:
            resp = await client.get(FX_API_URL, headers=HEADERS)
            resp.raise_for_status()
            rates = resp.json().get("rates", {})
            out: Dict[str, float] = {}
            if rates.get("INR"):
                out["USD-INR"] = float(rates["INR"])
                self._usdinr_rate = out["USD-INR"]
            if rates.get("JPY"):
                out["USD-JPY"] = float(rates["JPY"])
            if rates.get("EUR"):
                out["EUR-USD"] = 1.0 / float(rates["EUR"])
            if rates.get("GBP"):
                out["GBP-USD"] = 1.0 / float(rates["GBP"])
            if rates.get("AUD"):
                out["AUD-USD"] = 1.0 / float(rates["AUD"])
            return out
        except Exception:
            return {}

    async def _fetch_gold_spot_fallback(self, client: httpx.AsyncClient) -> float | None:
        """Use PAXG-USD (1 troy oz Gold proxy) from Coinbase/Binance if Yahoo GC=F is 429'd."""
        for url in (
            "https://api.coinbase.com/v2/prices/PAXG-USD/spot",
            "https://api.binance.com/api/v3/ticker/price?symbol=PAXGUSDT",
        ):
            try:
                r = await client.get(url, timeout=5.0)
                if r.status_code != 200:
                    continue
                d = r.json()
                if "data" in d and "amount" in d["data"]:
                    return float(d["data"]["amount"])
                if "price" in d:
                    return float(d["price"])
            except Exception:
                continue
        return None

    async def fetch_historical_candles(
        self, instrument: Instrument, timeframe: str, limit: int = 200
    ) -> List[NormalizedCandle]:
        interval, range_str = TF_TO_YAHOO.get(timeframe, ("5m", "5d"))
        async with httpx.AsyncClient(timeout=10.0) as client:
            data = await self._fetch_chart_payload(client, instrument.provider_symbol, interval, range_str)

        result = data.get("chart", {}).get("result", [])
        if not result:
            return []

        res0 = result[0]
        timestamps = res0.get("timestamp", [])
        quote = res0.get("indicators", {}).get("quote", [{}])[0]
        opens = quote.get("open", [])
        highs = quote.get("high", [])
        lows = quote.get("low", [])
        closes = quote.get("close", [])
        volumes = quote.get("volume", [])

        mult = self._quote_multiplier(instrument)
        candles: List[NormalizedCandle] = []
        for i, ts in enumerate(timestamps):
            o = opens[i] if i < len(opens) else None
            h = highs[i] if i < len(highs) else None
            l = lows[i] if i < len(lows) else None
            c = closes[i] if i < len(closes) else None
            v = volumes[i] if i < len(volumes) else 0
            if None in (o, h, l, c):
                continue
            candles.append(
                NormalizedCandle(
                    symbol=instrument.symbol,
                    timeframe=timeframe,
                    time=int(ts),
                    open=round(float(o) * mult, instrument.price_precision),
                    high=round(float(h) * mult, instrument.price_precision),
                    low=round(float(l) * mult, instrument.price_precision),
                    close=round(float(c) * mult, instrument.price_precision),
                    volume=float(v or 0),
                )
            )
        if timeframe == "4h" and candles:
            agg: Dict[int, NormalizedCandle] = {}
            for cd in candles:
                b = cd.time - (cd.time % 14400)
                if b not in agg:
                    agg[b] = NormalizedCandle(
                        symbol=cd.symbol, timeframe="4h", time=b,
                        open=cd.open, high=cd.high, low=cd.low, close=cd.close, volume=cd.volume
                    )
                else:
                    cur = agg[b]
                    cur.high = max(cur.high, cd.high)
                    cur.low = min(cur.low, cd.low)
                    cur.close = cd.close
                    cur.volume += cd.volume
            candles = [agg[k] for k in sorted(agg.keys())]
        return candles[-limit:]

    async def _fetch_tv_batch_quotes(self, client: httpx.AsyncClient) -> Dict[str, dict]:
        """Batch-fetch NSE/BSE and Commodity Futures in 2 cloud-safe POST requests."""
        out: Dict[str, dict] = {}
        india_tickers = [v for k, v in TV_TICKER_MAP.items() if v.startswith(("NSE:", "BSE:"))]
        fut_tickers = [v for k, v in TV_TICKER_MAP.items() if v.startswith(("COMEX:", "NYMEX:"))]
        cols = ["close", "change", "high", "low", "volume"]
        for url, tickers in ((TV_INDIA_SCAN, india_tickers), (TV_FUTURES_SCAN, fut_tickers)):
            try:
                r = await client.post(url, json={"symbols": {"tickers": tickers}, "columns": cols}, headers=HEADERS, timeout=8.0)
                if r.status_code != 200:
                    continue
                for row in r.json().get("data", []):
                    d = row.get("d", [])
                    if len(d) >= 4 and d[0] is not None:
                        out[row["s"]] = {
                            "price": float(d[0]),
                            "change": float(d[1] or 0.0),
                            "high": float(d[2] or d[0]),
                            "low": float(d[3] or d[0]),
                            "volume": float(d[4] or 0.0) if len(d) > 4 and d[4] is not None else 0.0,
                        }
            except Exception:
                continue
        return out

    async def fetch_initial_snapshots(self, instruments: List[Instrument]) -> Dict[str, NormalizedTick]:
        snapshots: Dict[str, NormalizedTick] = {}
        now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)

        async with httpx.AsyncClient(timeout=10.0) as client:
            # 1. Batch FX rates + TradingView India/Futures in 3 fast, cloud-safe requests
            fx_rates, tv_quotes = await asyncio.gather(
                self._fetch_fx_rates(client),
                self._fetch_tv_batch_quotes(client),
            )
            gold_spot_backup: float | None = None
            yahoo_cache: Dict[str, dict] = {}

            for inst in instruments:
                # Use FX API directly for forex pairs if available
                if inst.symbol in fx_rates:
                    price = fx_rates[inst.symbol]
                    self._last_prices[inst.symbol] = price
                    spread = max(inst.tick_size, price * 0.0002)
                    status_str, note_str = self._determine_feed_status(inst)
                    tick = NormalizedTick(
                        symbol=inst.symbol,
                        provider="open_er_api",
                        price=round(price, inst.price_precision),
                        bid=round(price - spread / 2, inst.price_precision),
                        ask=round(price + spread / 2, inst.price_precision),
                        change_24h_pct=0.0,
                        timestamp_ms=now_ms,
                        is_live=False,
                        feed_status=status_str,
                        source_note=note_str,
                    )
                    self._last_ticks[inst.symbol] = tick
                    snapshots[inst.symbol] = tick
                    continue

                # Use TradingView batch quote if available (cloud-safe, zero 429)
                tv_key = TV_TICKER_MAP.get(inst.provider_symbol)
                if tv_key and tv_key in tv_quotes:
                    q = tv_quotes[tv_key]
                    mult = self._quote_multiplier(inst)
                    price = q["price"] * mult
                    self._last_prices[inst.symbol] = price
                    spread = max(inst.tick_size, price * 0.0002)
                    status_str, note_str = self._determine_feed_status(inst)
                    tick = NormalizedTick(
                        symbol=inst.symbol,
                        provider="tv_scanner",
                        price=round(price, inst.price_precision),
                        bid=round(price - spread / 2, inst.price_precision),
                        ask=round(price + spread / 2, inst.price_precision),
                        volume_24h=q["volume"],
                        change_24h_pct=round(q["change"], 2),
                        high_24h=round(q["high"] * mult, inst.price_precision),
                        low_24h=round(q["low"] * mult, inst.price_precision),
                        timestamp_ms=now_ms,
                        is_live=(status_str == "LIVE"),
                        feed_status=status_str,
                        source_note=note_str,
                    )
                    self._last_ticks[inst.symbol] = tick
                    snapshots[inst.symbol] = tick
                    continue

                try:
                    if inst.provider_symbol in yahoo_cache:
                        meta = yahoo_cache[inst.provider_symbol]
                    else:
                        data = await self._fetch_chart_payload(client, inst.provider_symbol, "1m", "1d")
                        meta = data["chart"]["result"][0]["meta"]
                        yahoo_cache[inst.provider_symbol] = meta
                        await asyncio.sleep(0.15)  # Stagger requests to prevent cloud 429

                    raw_price = float(meta.get("regularMarketPrice") or 0)
                    raw_prev = float(meta.get("chartPreviousClose") or raw_price)
                    if raw_price <= 0:
                        raise ValueError("Empty regularMarketPrice")
                    if inst.symbol == "USD-INR":
                        self._usdinr_rate = raw_price
                    mult = self._quote_multiplier(inst)
                    price = raw_price * mult
                    prev_close = raw_prev * mult
                    self._last_prices[inst.symbol] = price
                    chg = ((price - prev_close) / prev_close * 100.0) if prev_close > 0 else 0.0
                    spread = max(inst.tick_size, price * 0.0002)
                    status_str, note_str = self._determine_feed_status(inst)
                    tick = NormalizedTick(
                        symbol=inst.symbol,
                        provider=self.name,
                        price=round(price, inst.price_precision),
                        bid=round(price - spread / 2, inst.price_precision),
                        ask=round(price + spread / 2, inst.price_precision),
                        volume_24h=float(meta.get("regularMarketVolume") or 0),
                        change_24h_pct=round(chg, 2),
                        high_24h=round(float(meta.get("regularMarketDayHigh") or raw_price) * mult, inst.price_precision),
                        low_24h=round(float(meta.get("regularMarketDayLow") or raw_price) * mult, inst.price_precision),
                        timestamp_ms=now_ms,
                        is_live=(status_str == "LIVE"),
                        feed_status=status_str,
                        source_note=note_str,
                    )
                    self._last_ticks[inst.symbol] = tick
                    snapshots[inst.symbol] = tick
                except Exception:
                    # Gold spot backup via PAXG-USD if Yahoo GC=F is rate-limited
                    if inst.provider_symbol == "GC=F":
                        if gold_spot_backup is None:
                            gold_spot_backup = await self._fetch_gold_spot_fallback(client)
                        if gold_spot_backup:
                            mult = self._quote_multiplier(inst)
                            price = gold_spot_backup * mult
                            self._last_prices[inst.symbol] = price
                            spread = max(inst.tick_size, price * 0.0003)
                            status_str, note_str = self._determine_feed_status(inst)
                            tick = NormalizedTick(
                                symbol=inst.symbol,
                                provider="paxg_gold_proxy",
                                price=round(price, inst.price_precision),
                                bid=round(price - spread / 2, inst.price_precision),
                                ask=round(price + spread / 2, inst.price_precision),
                                change_24h_pct=0.0,
                                timestamp_ms=now_ms,
                                is_live=False,
                                feed_status=status_str,
                                source_note="Derived via PAXG gold spot + USD/INR + MCX premium",
                            )
                            self._last_ticks[inst.symbol] = tick
                            snapshots[inst.symbol] = tick
                            continue

                    # Keep last successful tick if fresh (< 5 min) instead of flashing DISCONNECTED on 1 transient error
                    prev_tick = self._last_ticks.get(inst.symbol)
                    if prev_tick and (now_ms - prev_tick.timestamp_ms) < 300_000:
                        snapshots[inst.symbol] = prev_tick
                    else:
                        p = self._last_prices.get(inst.symbol, 100.0)
                        spread = max(inst.tick_size, p * 0.0003)
                        snapshots[inst.symbol] = NormalizedTick(
                            symbol=inst.symbol,
                            provider="multi_asset_fallback",
                            price=round(p, inst.price_precision),
                            bid=round(p - spread / 2, inst.price_precision),
                            ask=round(p + spread / 2, inst.price_precision),
                            change_24h_pct=0.0,
                            timestamp_ms=now_ms,
                            is_live=False,
                            feed_status="DISCONNECTED",
                            source_note="External quote unavailable; fallback price",
                        )

        return snapshots

    async def stream_ticks(self, instruments: List[Instrument]) -> AsyncIterator[NormalizedTick]:
        while True:
            snapshots = await self.fetch_initial_snapshots(instruments)
            for tick in snapshots.values():
                yield tick
            await asyncio.sleep(20.0)
