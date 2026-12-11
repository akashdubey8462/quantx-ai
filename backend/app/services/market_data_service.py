import time
from datetime import datetime, timezone
from typing import List, Dict, Any, Optional, Tuple
import httpx
import numpy as np
from app.core.config import settings
from app.schemas.market_data import CandleItem, CandleSummary, CandlesResponse

# In-memory fast cache with TTL
_candle_cache: Dict[str, Dict[str, Any]] = {}
_fx_cache: Dict[str, Dict[str, Any]] = {}

SUPPORTED_ASSETS = [
    {"symbol": "BTCUSDT", "name": "Bitcoin", "category": "Crypto", "icon": "₿", "pair": "BTC / USDT", "currency": "USDT", "currency_symbol": "$", "exchange": "Binance", "timezone": "UTC"},
    {"symbol": "ETHUSDT", "name": "Ethereum", "category": "Crypto", "icon": "Ξ", "pair": "ETH / USDT", "currency": "USDT", "currency_symbol": "$", "exchange": "Binance", "timezone": "UTC"},
    {"symbol": "SOLUSDT", "name": "Solana", "category": "Crypto", "icon": "◎", "pair": "SOL / USDT", "currency": "USDT", "currency_symbol": "$", "exchange": "Binance", "timezone": "UTC"},
    {"symbol": "AAPL", "name": "Apple Inc.", "category": "Stock", "icon": "", "pair": "AAPL / USD", "currency": "USD", "currency_symbol": "$", "exchange": "NASDAQ", "timezone": "America/New_York"},
    {"symbol": "NVDA", "name": "NVIDIA Corp.", "category": "Stock", "icon": "🎮", "pair": "NVDA / USD", "currency": "USD", "currency_symbol": "$", "exchange": "NASDAQ", "timezone": "America/New_York"},
    {"symbol": "TSLA", "name": "Tesla, Inc.", "category": "Stock", "icon": "⚡", "pair": "TSLA / USD", "currency": "USD", "currency_symbol": "$", "exchange": "NASDAQ", "timezone": "America/New_York"},
    {"symbol": "MSFT", "name": "Microsoft Corp.", "category": "Stock", "icon": "⊞", "pair": "MSFT / USD", "currency": "USD", "currency_symbol": "$", "exchange": "NASDAQ", "timezone": "America/New_York"},
    {"symbol": "RELIANCE.NS", "name": "Reliance Industries", "category": "Indian Stock", "icon": "🇮🇳", "pair": "RELIANCE / INR", "currency": "INR", "currency_symbol": "₹", "exchange": "NSE", "timezone": "Asia/Kolkata"},
    {"symbol": "TCS.NS", "name": "Tata Consultancy Services", "category": "Indian Stock", "icon": "🇮🇳", "pair": "TCS / INR", "currency": "INR", "currency_symbol": "₹", "exchange": "NSE", "timezone": "Asia/Kolkata"},
    {"symbol": "INFY.NS", "name": "Infosys Ltd.", "category": "Indian Stock", "icon": "🇮🇳", "pair": "INFY / INR", "currency": "INR", "currency_symbol": "₹", "exchange": "NSE", "timezone": "Asia/Kolkata"},
]


def _resample_4h(hourly: List[CandleItem]) -> List[CandleItem]:
    """Group 1h candles into 4-hour buckets without lookahead."""
    if not hourly:
        return []
    buckets: Dict[int, List[CandleItem]] = {}
    for c in hourly:
        bucket_ts = c.time - (c.time % (4 * 3600))
        buckets.setdefault(bucket_ts, []).append(c)
    merged: List[CandleItem] = []
    for bucket_ts in sorted(buckets):
        grp = sorted(buckets[bucket_ts], key=lambda item: item.time)
        merged.append(CandleItem(
            time=grp[0].time,
            open=grp[0].open,
            high=max(item.high for item in grp),
            low=min(item.low for item in grp),
            close=grp[-1].close,
            volume=round(sum(item.volume for item in grp), 2),
        ))
    return merged


class MarketDataService:
    @staticmethod
    def get_supported_assets() -> List[Dict[str, Any]]:
        return SUPPORTED_ASSETS

    @staticmethod
    def get_asset_meta(symbol: str) -> Dict[str, Any]:
        for asset in SUPPORTED_ASSETS:
            if asset["symbol"] == symbol:
                return asset
        if symbol.endswith(".NS") or symbol.endswith(".BO"):
            return {"symbol": symbol, "name": symbol, "category": "Indian Stock", "icon": "🇮🇳", "pair": f"{symbol} / INR", "currency": "INR", "currency_symbol": "₹", "exchange": "NSE", "timezone": "Asia/Kolkata"}
        if symbol.endswith("USDT"):
            return {"symbol": symbol, "name": symbol, "category": "Crypto", "icon": "₿", "pair": f"{symbol} / USDT", "currency": "USDT", "currency_symbol": "$", "exchange": "Binance", "timezone": "UTC"}
        return {"symbol": symbol, "name": symbol, "category": "Stock", "icon": "📈", "pair": f"{symbol} / USD", "currency": "USD", "currency_symbol": "$", "exchange": "US", "timezone": "America/New_York"}

    @classmethod
    async def get_usd_inr_rate(cls) -> Dict[str, Any]:
        """Fetch documented USD/INR spot rate from Yahoo Finance with 60s cache."""
        now = time.time()
        cached = _fx_cache.get("USDINR")
        if cached and (now - cached["fetched_at"]) < 60:
            return cached["data"]

        headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
        url = f"{settings.YAHOO_CHART_URL}/INR=X?range=5d&interval=1d"
        try:
            async with httpx.AsyncClient(headers=headers, timeout=8.0) as client:
                resp = await client.get(url)
                resp.raise_for_status()
                res = resp.json()["chart"]["result"][0]
            meta = res.get("meta", {})
            closes = [c for c in res["indicators"]["quote"][0]["close"] if c is not None]
            rate = float(meta.get("regularMarketPrice") or (closes[-1] if closes else 0.0))
            ts = int(meta.get("regularMarketTime") or (res["timestamp"][-1] if res.get("timestamp") else now))
            if rate <= 0:
                raise ValueError("Invalid USD/INR FX rate returned by provider")
            payload = {
                "pair": "USD/INR",
                "rate": round(rate, 4),
                "source": "Yahoo Finance (INR=X)",
                "timestamp": ts,
            }
            _fx_cache["USDINR"] = {"fetched_at": now, "data": payload}
            return payload
        except Exception as exc:
            raise ValueError(
                "USD/INR FX rate is currently unavailable from Yahoo Finance (INR=X); "
                "cannot settle an INR stock against a USD virtual cash account."
            ) from exc

    @staticmethod
    async def fetch_binance_candles(symbol: str, interval: str, limit: int) -> Tuple[List[CandleItem], str, str, Optional[str], Optional[int]]:
        sym = symbol if "USDT" in symbol else f"{symbol}USDT"
        valid_intervals = ["1m", "5m", "15m", "1h", "4h", "1d", "1w"]
        b_interval = interval if interval in valid_intervals else "1d"
        note = None
        if b_interval != interval:
            note = f"Binance interval '{interval}' unsupported; returned '{b_interval}'."
        url = f"{settings.BINANCE_REST_URL}/klines?symbol={sym}&interval={b_interval}&limit={limit}"

        async with httpx.AsyncClient(timeout=8.0) as client:
            resp = await client.get(url)
            resp.raise_for_status()
            raw = resp.json()

        candles = []
        for k in raw:
            candles.append(CandleItem(
                time=int(k[0] / 1000),
                open=round(float(k[1]), 2),
                high=round(float(k[2]), 2),
                low=round(float(k[3]), 2),
                close=round(float(k[4]), 2),
                volume=round(float(k[5]), 2),
            ))
        market_ts = candles[-1].time if candles else None
        return candles, b_interval, f"{limit} bars", note, market_ts

    @staticmethod
    async def fetch_yahoo_candles(symbol: str, interval: str, range_str: str) -> Tuple[List[CandleItem], str, str, Optional[str], Optional[int]]:
        headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
        notes = []

        # Map requested interval to true Yahoo Finance granularity
        interval_map = {
            "1m": "1m",
            "5m": "5m",
            "15m": "15m",
            "1h": "1h",
            "4h": "1h",   # Fetch 1h and resample cleanly into 4h bars
            "1d": "1d",
            "1w": "1wk",
        }
        y_interval = interval_map.get(interval, "1d")
        returned_interval = interval if interval in interval_map else "1d"
        if interval not in interval_map:
            notes.append(f"Requested interval '{interval}' unsupported; returned '1d'.")

        # Map range and honor Yahoo Finance intraday lookback caps
        y_range = range_str if range_str in ["1mo", "3mo", "6mo", "1y", "2y", "5y", "max"] else "1y"
        if range_str == "all":
            y_range = "5y"
        returned_range = y_range

        if y_interval == "1m" and y_range not in ("1d", "5d"):
            y_range = "5d"
            returned_range = "5d"
            notes.append(f"Yahoo Finance caps 1m history at 5 days (requested {range_str}).")
        elif y_interval in ("5m", "15m") and y_range not in ("1mo",):
            # Yahoo allows up to 60d for 5m/15m
            y_range = "60d"
            returned_range = "60d"
            notes.append(f"Yahoo Finance caps {interval} history at 60 days (requested {range_str}).")
        elif y_interval == "1h" and y_range in ("5y", "max"):
            y_range = "2y"
            returned_range = "2y"
            notes.append(f"Yahoo Finance caps {interval} history at 2 years (requested {range_str}).")

        url = f"{settings.YAHOO_CHART_URL}/{symbol}?range={y_range}&interval={y_interval}"
        async with httpx.AsyncClient(headers=headers, timeout=8.0) as client:
            resp = await client.get(url)
            resp.raise_for_status()
            res = resp.json()["chart"]["result"][0]

        meta = res.get("meta", {})
        ts = res.get("timestamp") or []
        q = res["indicators"]["quote"][0]
        candles = []
        for i, t in enumerate(ts):
            if q["open"][i] is not None and q["close"][i] is not None:
                o = round(float(q["open"][i]), 2)
                c = round(float(q["close"][i]), 2)
                h = round(float(q["high"][i]) if q["high"][i] is not None else max(o, c), 2)
                l = round(float(q["low"][i]) if q["low"][i] is not None else min(o, c), 2)
                candles.append(CandleItem(
                    time=int(t),
                    open=o,
                    high=max(h, o, c),
                    low=min(l, o, c),
                    close=c,
                    volume=round(float(q["volume"][i] or 0.0), 2),
                ))

        if interval == "4h":
            candles = _resample_4h(candles)
            notes.append("4h bars resampled chronologically from Yahoo Finance 1h candles.")

        market_ts = int(meta.get("regularMarketTime") or (candles[-1].time if candles else 0)) or None
        note_text = " ".join(notes) if notes else None
        return candles, returned_interval, returned_range, note_text, market_ts

    @staticmethod
    def generate_fallback_candles(symbol: str, count: int = 200) -> List[CandleItem]:
        """High-fidelity procedural market simulator using Brownian motion with drift."""
        now = int(time.time())
        day_secs = 86400
        base_price = (
            65000.0 if "BTC" in symbol else
            3200.0 if "ETH" in symbol else
            180.0 if "SOL" in symbol else
            1300.0 if symbol == "RELIANCE.NS" else
            4000.0 if symbol == "TCS.NS" else
            1800.0 if symbol == "INFY.NS" else
            240.0
        )
        volatility = base_price * 0.02

        candles = []
        cur_price = base_price * 0.95
        for i in range(count):
            t = now - (count - i) * day_secs
            noise = float(np.random.normal(0, volatility))
            drift = base_price * 0.0004
            o = max(1.0, cur_price + noise * 0.3)
            c = max(1.0, o + noise * 0.7 + drift)
            h = max(o, c) + abs(noise * 0.5)
            l = min(o, c) - abs(noise * 0.5)
            v = float(np.random.uniform(5000, 50000))
            cur_price = c
            candles.append(CandleItem(
                time=t,
                open=round(o, 2),
                high=round(h, 2),
                low=round(l, 2),
                close=round(c, 2),
                volume=round(v, 2)
            ))
        return candles

    @classmethod
    async def get_candles(
        cls,
        symbol: str = "BTCUSDT",
        interval: str = "1d",
        range_str: str = "1y"
    ) -> CandlesResponse:
        cache_key = f"{symbol}_{interval}_{range_str}"
        now = time.time()

        # Check cache
        if cache_key in _candle_cache and (now - _candle_cache[cache_key]["time"]) < settings.CANDLE_CACHE_TTL:
            return _candle_cache[cache_key]["data"]

        meta = cls.get_asset_meta(symbol)
        is_crypto = meta["category"] == "Crypto"
        limit_map = {"1mo": 35, "3mo": 95, "6mo": 185, "1y": 365, "5y": 1000, "all": 1000}
        limit = limit_map.get(range_str, 365)

        source = "Binance" if is_crypto else ("Yahoo Finance (NSE)" if symbol.endswith(".NS") else "Yahoo Finance")
        candles: List[CandleItem] = []
        returned_interval = interval
        returned_range = range_str
        interval_note: Optional[str] = None
        market_ts: Optional[int] = None
        quote_status = "last_close"

        try:
            if is_crypto:
                candles, returned_interval, _, interval_note, market_ts = await cls.fetch_binance_candles(symbol, interval, limit)
                quote_status = "live"
            else:
                candles, returned_interval, returned_range, interval_note, market_ts = await cls.fetch_yahoo_candles(symbol, interval, range_str)
                from app.services.market_calendar import is_session_open
                quote_status = "delayed" if is_session_open(symbol, datetime.now(timezone.utc)) else "last_close"
        except Exception:
            # Fallback on network isolation or third-party API outage
            source = "Simulated history"
            quote_status = "simulated"
            returned_interval = "1d"
            if interval != "1d":
                interval_note = f"Provider unavailable for {interval}; showing simulated daily candles."
            candles = cls.generate_fallback_candles(symbol, limit)
            market_ts = candles[-1].time if candles else None

        # Deduplicate and sort chronologically
        seen = set()
        cleaned: List[CandleItem] = []
        for c in candles:
            if c.time not in seen:
                seen.add(c.time)
                cleaned.append(c)
        cleaned.sort(key=lambda x: x.time)

        # Compute summary statistics
        latest = cleaned[-1] if cleaned else CandleItem(time=0, open=0, high=0, low=0, close=0, volume=0)
        if market_ts is None and latest.time > 0:
            market_ts = latest.time
        highest = max((c.high for c in cleaned), default=latest.high)
        lowest = min((c.low for c in cleaned), default=latest.low)
        change_rate = latest.close - latest.open
        change_pct = ((latest.close - latest.open) / latest.open * 100) if latest.open > 0 else 0.0
        amplitude = ((latest.high - latest.low) / latest.low * 100) if latest.low > 0 else 0.0

        summary = CandleSummary(
            time=latest.time,
            open=latest.open,
            high=latest.high,
            low=latest.low,
            close=latest.close,
            volume=latest.volume,
            change_rate=round(change_rate, 2),
            change_percent=round(change_pct, 2),
            amplitude=round(amplitude, 2),
            highest=round(highest, 2),
            lowest=round(lowest, 2),
        )

        response = CandlesResponse(
            source=source,
            symbol=symbol,
            interval=returned_interval,
            requested_interval=interval,
            range=returned_range,
            requested_range=range_str,
            interval_note=interval_note,
            quote_status=quote_status,
            market_timestamp=market_ts,
            currency=meta["currency"],
            currency_symbol=meta["currency_symbol"],
            timezone=meta["timezone"],
            count=len(cleaned),
            candles=cleaned,
            summary=summary,
        )

        _candle_cache[cache_key] = {"time": now, "data": response}
        return response
