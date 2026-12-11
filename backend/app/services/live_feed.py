"""Shared upstream connections and provider-native historical bars for the live terminal."""
import asyncio
import json
import math
from collections import defaultdict
from datetime import datetime, timedelta

import httpx
from websockets.asyncio.client import connect

from app.core.config import settings
from app.services.market_calendar import (
    CRYPTO,
    INDIA_STOCKS,
    IST,
    NY,
    STOCKS,
    UTC,
    is_session_open,
)
from app.services.market_data_service import MarketDataService

ALPACA_WS = "wss://stream.data.alpaca.markets/v2/iex"
ALL_LIVE_SYMBOLS = CRYPTO + STOCKS + INDIA_STOCKS


def source(symbol: str) -> str:
    if symbol in CRYPTO:
        return "Binance Spot"
    if symbol in INDIA_STOCKS or symbol.endswith(".NS") or symbol.endswith(".BO"):
        return "Yahoo Finance (NSE)"
    return "Alpaca IEX"


def feed_descriptor(symbol: str, now: datetime | None = None) -> dict:
    meta = MarketDataService.get_asset_meta(symbol)
    if symbol in CRYPTO:
        return {
            "source": "Binance Spot",
            "feed_mode": "live",
            "live_supported": True,
            "requires_credentials": False,
            "currency": meta["currency"],
            "currency_symbol": meta["currency_symbol"],
            "timezone": meta["timezone"],
            "setup_note": "",
        }
    if symbol in INDIA_STOCKS or symbol.endswith(".NS") or symbol.endswith(".BO"):
        session_open = is_session_open(symbol, now)
        return {
            "source": "Yahoo Finance (NSE)",
            "feed_mode": "delayed" if session_open else "historical",
            "live_supported": False,
            "requires_credentials": False,
            "currency": meta["currency"],
            "currency_symbol": meta["currency_symbol"],
            "timezone": meta["timezone"],
            "setup_note": (
                "Yahoo Finance delivers delayed NSE 1-minute snapshots during market hours (09:15–15:30 IST) "
                "and historical bars after close. True real-time NSE streaming requires a broker feed key on the backend."
            ),
        }
    has_alpaca = bool(settings.ALPACA_API_KEY and settings.ALPACA_API_SECRET)
    if not has_alpaca:
        return {
            "source": "Alpaca IEX",
            "feed_mode": "setup",
            "live_supported": False,
            "requires_credentials": True,
            "currency": meta["currency"],
            "currency_symbol": meta["currency_symbol"],
            "timezone": meta["timezone"],
            "setup_note": "Set ALPACA_API_KEY and ALPACA_API_SECRET in backend/.env for US stock feeds.",
        }
    session_open = is_session_open(symbol, now)
    return {
        "source": "Alpaca IEX",
        "feed_mode": "live" if session_open else "historical",
        "live_supported": True,
        "requires_credentials": True,
        "currency": meta["currency"],
        "currency_symbol": meta["currency_symbol"],
        "timezone": meta["timezone"],
        "setup_note": "",
    }


def stock_headers():
    if not settings.ALPACA_API_KEY or not settings.ALPACA_API_SECRET:
        raise ValueError("Stock feed needs Alpaca credentials")
    return {"APCA-API-KEY-ID": settings.ALPACA_API_KEY.get_secret_value(),
            "APCA-API-SECRET-KEY": settings.ALPACA_API_SECRET.get_secret_value()}


def epoch(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()


def bar(stamp, o, h, l, c, v):
    values = [float(x) for x in (o, h, l, c, v)]
    o, h, l, c, v = values
    if (not all(map(math.isfinite, values)) or min(o, h, l, c) <= 0
            or h < max(o, c) or l > min(o, c) or v < 0 or stamp <= 0):
        raise ValueError("Invalid provider bar")
    return dict(time=int(stamp), open=o, high=h, low=l, close=c, volume=v)


async def binance_bars(symbol, interval, limit, end=None):
    params = dict(symbol=symbol, interval=interval, limit=limit)
    if end is not None:
        params["endTime"] = int(end.timestamp() * 1000) - 1
    async with httpx.AsyncClient(timeout=8) as client:
        reply = await client.get(settings.LIVE_BINANCE_REST + "/klines", params=params)
        reply.raise_for_status()
        return [bar(k[0] / 1000, *k[1:6]) for k in reply.json()]


async def yahoo_bars(symbol: str, interval: str, range_str: str):
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
    url = f"{settings.YAHOO_CHART_URL}/{symbol}"
    async with httpx.AsyncClient(headers=headers, timeout=10) as client:
        reply = await client.get(url, params={"range": range_str, "interval": interval})
        reply.raise_for_status()
        res = reply.json()["chart"]["result"][0]
    ts = res.get("timestamp") or []
    quote = res["indicators"]["quote"][0]
    items = []
    for idx, t in enumerate(ts):
        o, h, l, c = quote["open"][idx], quote["high"][idx], quote["low"][idx], quote["close"][idx]
        v = quote["volume"][idx] if quote.get("volume") else 0.0
        if None in (o, h, l, c):
            continue
        try:
            items.append(bar(t, o, h, l, c, v or 0.0))
        except ValueError:
            continue
    return sorted(items, key=lambda item: item["time"])


async def stock_bars(symbol, interval, start, end, *, recent=False):
    params = dict(symbols=symbol, timeframe=interval, start=start.isoformat(), end=end.isoformat(),
                  feed="iex", adjustment="raw", limit=180 if recent else 10000,
                  sort="desc" if recent else "asc")
    items = []
    async with httpx.AsyncClient(headers=stock_headers(), timeout=15) as client:
        while True:
            reply = await client.get("https://data.alpaca.markets/v2/stocks/bars", params=params)
            reply.raise_for_status()
            data = reply.json()
            for k in data.get("bars", {}).get(symbol, []):
                items.append(bar(epoch(k["t"]), k["o"], k["h"], k["l"], k["c"], k["v"]))
            token = data.get("next_page_token")
            if recent or not token:
                return sorted(items, key=lambda k: k["time"])
            params["page_token"] = token


async def minute_history(symbol):
    if symbol in CRYPTO:
        return await binance_bars(symbol, "1m", 180)
    if symbol in INDIA_STOCKS or symbol.endswith(".NS") or symbol.endswith(".BO"):
        return (await yahoo_bars(symbol, "1m", "5d"))[-180:]
    now = datetime.now(UTC)
    return await stock_bars(symbol, "1Min", now - timedelta(days=8), now, recent=True)


class SubscriptionError(Exception):
    """Safe provider status text for clients."""


class FeedHub:
    def __init__(self):
        self.listeners = defaultdict(set)
        self.status = {}
        self.latest = {}

    def publish(self, symbol, event):
        if event["type"] == "status":
            self.status[symbol] = event
        else:
            key = (symbol, event["type"])
            previous = self.latest.get(key)
            if previous is None or event["time"] >= previous["time"]:
                self.latest[key] = event
        for queue in self.listeners[symbol]:
            if queue.full():
                queue.get_nowait()
            queue.put_nowait(event)

    def set_status(self, symbols, state, message):
        for symbol in symbols:
            self.publish(symbol, dict(type="status", state=state, message=message))

    async def upstream(self, stocks):
        symbols = STOCKS if stocks else CRYPTO
        if stocks and not (settings.ALPACA_API_KEY and settings.ALPACA_API_SECRET):
            self.set_status(symbols, "setup", "Set ALPACA_API_KEY and ALPACA_API_SECRET on the backend.")
            return
        delay = 1
        url = ALPACA_WS if stocks else settings.LIVE_BINANCE_WS
        while True:
            self.set_status(symbols, "connecting", "Connecting to provider")
            problem = "Provider disconnected"
            try:
                async with connect(url, open_timeout=10, close_timeout=2, ping_interval=20,
                                   ping_timeout=20, max_size=8 * 1024 * 1024) as ws:
                    if stocks:
                        headers = stock_headers()
                        await ws.send(json.dumps(dict(action="auth", key=headers["APCA-API-KEY-ID"],
                                                      secret=headers["APCA-API-SECRET-KEY"])))
                    else:
                        await ws.send(json.dumps(dict(method="SUBSCRIBE", id=1,
                                                      params=[s.lower() + "@kline_1m" for s in symbols])))
                    async for raw in ws:
                        packet = json.loads(raw)
                        if stocks:
                            for msg in packet:
                                kind = msg.get("T")
                                if kind == "error":
                                    if msg.get("code") in (401, 402, 409):
                                        raise SubscriptionError("Alpaca authentication or feed access rejected")
                                    if msg.get("code") == 406:
                                        raise SubscriptionError("Alpaca connection limit reached")
                                    raise SubscriptionError("Alpaca subscription interrupted")
                                if kind == "success" and msg.get("msg") == "authenticated":
                                    await ws.send(json.dumps(dict(action="subscribe", bars=STOCKS,
                                                                  updatedBars=STOCKS, trades=STOCKS)))
                                elif kind == "subscription":
                                    self.set_status(symbols, "connected", "Waiting for market updates")
                                elif msg.get("S") in STOCKS:
                                    self.stock_event(msg)
                        elif packet.get("e") == "kline":
                            self.crypto_event(packet)
                        elif packet.get("id") == 1 and packet.get("result", "error") is None:
                            self.set_status(symbols, "connected", "Waiting for market updates")
                        elif "code" in packet or packet.get("e") == "serverShutdown":
                            raise ValueError("Binance stream interrupted")
                        if (stocks and any(m.get("T") in ("b", "t") for m in packet)) or (
                                not stocks and packet.get("e") == "kline"):
                            delay = 1
            except asyncio.CancelledError:
                raise
            except SubscriptionError as exc:
                problem = str(exc)
            except Exception:
                pass  # Status is public. Upstream exceptions can include connection details.
            self.set_status(symbols, "offline", problem + " · reconnecting")
            await asyncio.sleep(delay)
            delay = min(delay * 2, 60)

    def crypto_event(self, packet):
        k = packet["k"]
        if k["s"] not in CRYPTO or k["i"] != "1m":
            return
        candle = bar(k["t"] / 1000, k["o"], k["h"], k["l"], k["c"], k["v"])
        self.publish(k["s"], dict(type="bar", time=packet["E"] / 1000, candle=candle))
        self.publish(k["s"], dict(type="price", time=packet["E"] / 1000, price=candle["close"]))

    def stock_event(self, msg):
        stamp = epoch(msg["t"])
        if msg["T"] in ("b", "u"):
            candle = bar(stamp, msg["o"], msg["h"], msg["l"], msg["c"], msg["v"])
            self.publish(msg["S"], dict(type="bar", time=stamp + 60, candle=candle))
        elif msg["T"] == "t" and math.isfinite(msg["p"]) and msg["p"] > 0:
            self.publish(msg["S"], dict(type="price", time=stamp, price=msg["p"]))


hub = FeedHub()
