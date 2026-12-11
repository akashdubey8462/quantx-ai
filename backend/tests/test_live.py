import asyncio
import json
from datetime import date, datetime, timedelta

import pytest
from sqlalchemy import delete
from websockets.asyncio.server import serve

from app.core.config import settings
from app.database.session import SessionLocal
from app.models.forward import ForwardForecast
from app.services import forward_service as forward
from app.services import live_feed as feed
from app.services.market_calendar import IST
from app.services.replay_service import get_book


def test_crypto_websocket_reconnects_and_resubscribes(monkeypatch):
    async def run():
        hub = feed.FeedHub()
        queue = asyncio.Queue()
        hub.listeners["BTCUSDT"].add(queue)
        connections = []
        async def upstream(ws):
            request = json.loads(await ws.recv())
            connections.append(request["params"])
            await ws.send(json.dumps({"id": 1, "result": None}))
            index = len(connections)
            await ws.send(json.dumps({"e":"kline","E": 1800000000000 + index * 1000,
                "k":{"s":"BTCUSDT","i":"1m","t":1800000000000,"o":"10","h":"13","l":"9",
                     "c":str(10+index),"v":"8"}}))
            if index > 1:
                await ws.wait_closed()
        async with serve(upstream, "127.0.0.1", 0) as server:
            port = server.sockets[0].getsockname()[1]
            monkeypatch.setattr(settings, "LIVE_BINANCE_WS", f"ws://127.0.0.1:{port}")
            task = asyncio.create_task(hub.upstream(False))
            try:
                prices, states = [], []
                async with asyncio.timeout(10):
                    while len(prices) < 2:
                        event = await queue.get()
                        if event["type"] == "price": prices.append(event["price"])
                        if event["type"] == "status": states.append(event["state"])
                assert prices == [11, 12] and "offline" in states
                assert connections[0] == connections[1] == [s.lower()+"@kline_1m" for s in feed.CRYPTO]
            finally:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
    asyncio.run(run())


def test_stock_stream_timestamps_and_corrections():
    hub = feed.FeedHub()
    event = dict(T="t", S="AAPL", t="2026-07-06T14:00:22.111Z", p=201.2)
    hub.stock_event(event)
    hub.stock_event({**event, "t":"2026-07-06T13:59:00Z","p":101.0})
    assert hub.latest["AAPL", "price"]["price"] == 201.2
    candle = dict(T="b", S="AAPL", t="2026-07-06T14:00:00Z", o=201,h=203,l=198,c=199,v=500)
    hub.stock_event(candle)
    hub.stock_event({**candle, "T":"u", "c":202})
    assert hub.latest["AAPL", "bar"]["candle"]["close"] == 202


def test_calendar_and_intraday_boundaries():
    friday = date(2026,11,27)  # US half-day following Thanksgiving
    opening, close = forward.bounds("AAPL", friday)
    assert close.hour == 18 and close.minute == 0
    assert forward.next_date("AAPL", friday) == date(2026,11,30)
    assert forward.latest_closed("AAPL", opening) == date(2026,11,25)
    assert forward.eligible("AAPL", friday, close+timedelta(minutes=2))
    assert not forward.eligible("AAPL", friday, close+timedelta(minutes=12))
    def point(stamp, price):
        return feed.bar(stamp.timestamp(),price,price,price,price,10)
    bars = [point(opening-timedelta(minutes=15), 1000),point(opening,106),
            point(close-timedelta(minutes=15),109),point(close,2000)]
    result = forward.aggregate_sessions(bars)[friday]
    assert (result.open,result.close,result.high,result.low,result.volume)==(106,109,109,106,20)
    assert not forward.aggregate_sessions(bars[:2])


def test_indian_exchange_calendar_and_feed_labels(client, monkeypatch):
    thursday = date(2026, 12, 10)
    opened, closed = forward.bounds("RELIANCE.NS", thursday)
    assert opened.astimezone(IST).hour == 9 and opened.astimezone(IST).minute == 15
    assert closed.astimezone(IST).hour == 15 and closed.astimezone(IST).minute == 30
    assert forward.next_date("RELIANCE.NS", date(2026, 12, 11)) == date(2026, 12, 14)

    # During NSE open hours -> labeled "delayed"
    open_desc = feed.feed_descriptor("RELIANCE.NS", opened + timedelta(hours=1))
    assert open_desc["feed_mode"] == "delayed"
    assert open_desc["currency"] == "INR" and open_desc["currency_symbol"] == "₹"
    assert open_desc["timezone"] == "Asia/Kolkata"

    # Outside NSE open hours -> labeled "historical"
    closed_desc = feed.feed_descriptor("RELIANCE.NS", closed + timedelta(hours=2))
    assert closed_desc["feed_mode"] == "historical"

    # Mock Yahoo intraday bars and check /history succeeds without Alpaca credentials
    monkeypatch.setattr(settings, "ALPACA_API_KEY", None)
    async def fake_minute_history(symbol):
        return [feed.bar(int(opened.timestamp()), 1300, 1305, 1298, 1302, 5000)]
    monkeypatch.setattr("app.api.v1.endpoints.live.minute_history", fake_minute_history)
    res = client.get("/api/v1/live/RELIANCE.NS/history")
    assert res.status_code == 200
    body = res.json()
    assert body["currency"] == "INR" and body["currency_symbol"] == "₹"
    assert body["feed_mode"] in ("delayed", "historical")

    # Disconnected/failing provider returns 503 cleanly
    async def broken_history(symbol):
        raise RuntimeError("Upstream down")
    monkeypatch.setattr("app.api.v1.endpoints.live.minute_history", broken_history)
    assert client.get("/api/v1/live/RELIANCE.NS/history").status_code == 503


def test_forecast_is_locked_once_with_range_and_settled(monkeypatch, client):
    origin = date(2026, 4, 1)
    sym = "BTCUSDT"
    with SessionLocal.begin() as db:
        db.execute(delete(ForwardForecast).where(ForwardForecast.symbol == sym))
    close = forward.bounds(sym, origin)[1]
    rows = get_book().history[:120]
    candles = {origin - timedelta(days=len(rows) - i - 1): c for i, c in enumerate(rows)}
    target = forward.next_date(sym, origin)
    # Later candles may be present in a provider response; ML cannot see them.
    future = rows[-1].model_copy(update={"close": 99999})
    candles[target] = future
    calls = []
    def predict(history):
        calls.append(history)
        return {
            "predicted_price": 200.25,
            "range_low": 190.0,
            "range_high": 210.0,
            "range_calibrated": True,
            "calibration_samples": 24,
            "regime": "Trending",
        }
    monkeypatch.setattr(forward.MLPredictionService, "train_and_predict", predict)
    async def provider(symbol, through, training):
        return candles
    monkeypatch.setattr(forward, "daily_history", provider)
    run = lambda now: asyncio.run(forward.reconcile(sym, lambda: now))
    run(close - timedelta(seconds=1))
    assert not calls
    run(close + timedelta(minutes=2))
    run(close + timedelta(minutes=3))
    assert calls == [rows]
    res1 = client.get("/api/v1/live/BTCUSDT/forecasts").json()
    log = res1["rows"]
    assert len(log) == 1 and log[0]["actual"] is None and log[0]["predicted"] == 200.25
    assert log[0]["range_low"] == 190.0 and log[0]["range_high"] == 210.0
    assert log[0]["regime"] == "Trending"

    # Startup after downtime scores the original target without changing forecast, range, or regime.
    run(close + timedelta(days=3))
    res2 = client.get("/api/v1/live/BTCUSDT/forecasts").json()
    result = res2["rows"]
    assert len(result) == 1 and result[0]["actual"] == 99999
    assert result[0]["range_low"] == 190.0 and result[0]["range_high"] == 210.0
    assert result[0]["regime"] == "Trending"
    assert result[0]["in_range"] is False
    assert result[0]["model_error"] == 99798.75
    assert result[0]["locked_at"] == log[0]["locked_at"]
    assert result[0]["scored_at"] > result[0]["locked_at"]

    # Fewer than 5 scored forecasts -> coverage reports calibrating state; empty regimes handle 0 samples.
    assert res2["coverage"]["total"] == 1
    assert "calibrating" in res2["coverage"]["text"].lower()
    assert res2["scorecard"]["groups"]["Trending"]["sessions"] == 1
    assert res2["scorecard"]["groups"]["High Volatility"]["sessions"] == 0


def test_stock_setup_and_unknown_symbol(client, monkeypatch):
    monkeypatch.setattr(settings, "ALPACA_API_KEY", None)
    assert client.get("/api/v1/live/AAPL/history").status_code == 503
    assert client.get("/api/v1/live/UNKNOWN/history").status_code == 404


def test_stock_handshake_and_subscription(monkeypatch):
    from pydantic import SecretStr
    monkeypatch.setattr(settings, "ALPACA_API_KEY", SecretStr("fixture-key"))
    monkeypatch.setattr(settings, "ALPACA_API_SECRET", SecretStr("fixture-secret"))

    async def run():
        hub = feed.FeedHub()
        queue = asyncio.Queue()
        hub.listeners["AAPL"].add(queue)
        requests = []

        async def provider(ws):
            await ws.send(json.dumps([{"T":"success","msg":"connected"}]))
            requests.append(json.loads(await ws.recv()))
            await ws.send(json.dumps([{"T":"success","msg":"authenticated"}]))
            requests.append(json.loads(await ws.recv()))
            await ws.send(json.dumps([{"T":"subscription","bars":list(feed.STOCKS)},
                                      {"T":"t","S":"AAPL","t":"2026-11-27T16:30:05Z","p":210.5}]))
            await ws.wait_closed()

        async with serve(provider, "127.0.0.1", 0) as server:
            monkeypatch.setattr(feed, "ALPACA_WS", "ws://127.0.0.1:" + str(server.sockets[0].getsockname()[1]))
            task = asyncio.create_task(hub.upstream(True))
            try:
                async with asyncio.timeout(8):
                    while (event := await queue.get())["type"] != "price":
                        assert "fixture-" not in str(event)
                assert event["price"] == 210.5
                assert requests[0] == {"action":"auth","key":"fixture-key","secret":"fixture-secret"}
                assert requests[1]["bars"] == list(feed.STOCKS)
                assert requests[1]["trades"] == list(feed.STOCKS)
            finally:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
    asyncio.run(run())
