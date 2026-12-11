import time
import httpx
import numpy as np

from app.models.paper_trading import Trade
from app.database.session import SessionLocal
from app.schemas.market_data import CandleItem, CandlesResponse
from app.services.market_data_service import MarketDataService, _candle_cache
from app.services.paper_trading_service import PaperTradingService
from app.services.regime_service import interpret_forecast


def _make_candles(base=1800.0, count=120, start_ts=1750000000, step=86400):
    rng = np.random.default_rng(42)
    candles = []
    price = base
    for i in range(count):
        move = float(rng.normal(0.0, base * 0.025))
        o = max(10.0, price)
        c = max(10.0, o + move)
        h = max(o, c) + abs(move * 0.4)
        l = min(o, c) - abs(move * 0.4)
        candles.append(CandleItem(
            time=start_ts + i * step,
            open=round(o, 2),
            high=round(h, 2),
            low=round(l, 2),
            close=round(c, 2),
            volume=100000.0,
        ))
        price = c
    return candles


def test_portfolio_win_rate_zero_closed_and_partial_exits(client, monkeypatch):
    assert client.post("/api/v1/paper/reset").status_code == 200

    price_box = {"close": 50000.0}
    async def mock_candles(symbol="BTCUSDT", interval="1d", range_str="1y"):
        candles = _make_candles(base=price_box["close"], count=60)
        candles[-1] = candles[-1].model_copy(update={"close": price_box["close"], "high": price_box["close"] + 50, "low": price_box["close"] - 50})
        return CandlesResponse(
            source="Binance", symbol=symbol, interval="1d", range=range_str,
            quote_status="live", market_timestamp=candles[-1].time,
            currency="USDT", currency_symbol="$", timezone="UTC",
            count=len(candles), candles=candles,
        )
    monkeypatch.setattr(MarketDataService, "get_candles", mock_candles)

    # Open 1 position: win rate must NOT be 66.7%; must report None / 0 closed trades
    buy = client.post("/api/v1/paper/orders", json={
        "symbol": "BTCUSDT", "side": "BUY", "order_type": "MARKET", "quantity": 1.0, "reason": "model_signal",
    })
    assert buy.status_code == 200
    analytics1 = client.get("/api/v1/portfolio/analytics").json()
    assert analytics1["closed_trades_count"] == 0
    assert analytics1["win_rate"] is None
    assert analytics1["winning_trades_count"] == 0
    assert analytics1["losing_trades_count"] == 0
    assert analytics1["open_positions_count"] == 1

    # Partial exit #1 at profit ($55,000)
    price_box["close"] = 55000.0
    sell1 = client.post("/api/v1/paper/orders", json={
        "symbol": "BTCUSDT", "side": "SELL", "order_type": "MARKET", "quantity": 0.4,
    })
    assert sell1.status_code == 200

    # Partial exit #2 at loss ($42,000)
    price_box["close"] = 42000.0
    sell2 = client.post("/api/v1/paper/orders", json={
        "symbol": "BTCUSDT", "side": "SELL", "order_type": "MARKET", "quantity": 0.6,
    })
    assert sell2.status_code == 200

    analytics2 = client.get("/api/v1/portfolio/analytics").json()
    assert analytics2["closed_trades_count"] == 2
    assert analytics2["winning_trades_count"] == 1
    assert analytics2["losing_trades_count"] == 1
    assert analytics2["win_rate"] == 50.0

    # Decision journal preserves original reason and reconciles net P&L with account realized_pnl
    journal = client.get("/api/v1/paper/journal").json()
    assert len(journal["closed_trades"]) == 2
    assert all(ct["reason"] == "model_signal" for ct in journal["closed_trades"])
    acc = client.get("/api/v1/paper/account").json()
    assert abs(sum(ct["net_pnl_usd"] for ct in journal["closed_trades"]) - acc["total_realized_pnl"]) <= 0.05


def test_paper_journal_preserves_legacy_trades_and_inr_fx(client, monkeypatch):
    assert client.post("/api/v1/paper/reset").status_code == 200

    # Insert a legacy BUY+SELL pair with reason=None directly into isolated test DB
    with SessionLocal.begin() as db:
        acc = PaperTradingService.get_or_create_account(db)
        db.add(Trade(account_id=acc.id, symbol="AAPL", side="BUY", quantity=2.0, execution_price=200.0, fee=0.40, timestamp=1700000000))
        db.add(Trade(account_id=acc.id, symbol="AAPL", side="SELL", quantity=2.0, execution_price=210.0, fee=0.42, timestamp=1700100000))

    journal = client.get("/api/v1/paper/journal").json()
    assert len(journal["closed_trades"]) == 1
    legacy = journal["closed_trades"][0]
    assert legacy["reason"] == "unspecified"
    assert abs(legacy["net_pnl_usd"] - (20.0 - 0.82)) <= 0.02

    # INR order with documented FX vs unavailable FX
    async def mock_inr_candles(symbol="RELIANCE.NS", interval="1d", range_str="1y"):
        candles = _make_candles(base=1300.0, count=60)
        candles[-1] = candles[-1].model_copy(update={"close": 1275.0})
        return CandlesResponse(
            source="Yahoo Finance (NSE)", symbol=symbol, interval="1d", range=range_str,
            quote_status="last_close", market_timestamp=candles[-1].time,
            currency="INR", currency_symbol="₹", timezone="Asia/Kolkata",
            count=len(candles), candles=candles,
        )
    monkeypatch.setattr(MarketDataService, "get_candles", mock_inr_candles)

    async def broken_fx():
        raise ValueError("USD/INR FX rate is currently unavailable")
    monkeypatch.setattr(MarketDataService, "get_usd_inr_rate", broken_fx)
    fail_inr = client.post("/api/v1/paper/orders", json={"symbol": "RELIANCE.NS", "side": "BUY", "quantity": 1})
    assert fail_inr.status_code == 400
    assert "FX" in fail_inr.json()["detail"]

    async def ok_fx():
        return {"pair": "USD/INR", "rate": 85.0, "source": "Yahoo Finance (INR=X)", "timestamp": 1796896800}
    monkeypatch.setattr(MarketDataService, "get_usd_inr_rate", ok_fx)
    ok_inr = client.post("/api/v1/paper/orders", json={"symbol": "RELIANCE.NS", "side": "BUY", "quantity": 10, "reason": "practice"})
    assert ok_inr.status_code == 200
    order = ok_inr.json()
    assert order["quote_currency"] == "INR"
    assert order["quote_price"] == 1275.0
    assert order["fx_source"] == "Yahoo Finance (INR=X)"
    assert abs(order["filled_price"] - (1275.0 / 85.0)) <= 0.01


def test_backtest_accounting_reconciles_all_costs_once(client, monkeypatch):
    candles = _make_candles(base=1800.0, count=140)
    async def mock_candles(symbol="INFY.NS", interval="1d", range_str="1y"):
        return CandlesResponse(
            source="Yahoo Finance (NSE)", symbol=symbol, interval=interval, range=range_str,
            quote_status="last_close", market_timestamp=candles[-1].time,
            currency="INR", currency_symbol="₹", timezone="Asia/Kolkata",
            count=len(candles), candles=candles,
        )
    monkeypatch.setattr(MarketDataService, "get_candles", mock_candles)

    res = client.post("/api/v1/backtest/run", json={
        "symbol": "INFY.NS", "strategy": "SMA_CROSSOVER", "interval": "1d", "range": "1y", "initial_capital": 100000.0,
    })
    assert res.status_code == 200
    bt = res.json()
    assert bt["currency"] == "INR"
    assert bt["total_trades"] > 0
    # Final capital must reconcile identically with starting capital + sum(net trade P&L)
    assert abs((bt["initial_capital"] + bt["total_net_trade_pnl"]) - bt["final_capital"]) <= 0.25
    assert abs((bt["total_entry_fees"] + bt["total_exit_fees"]) - bt["total_fees"]) <= 0.10
    for tr in bt["trades"]:
        reconciled = tr["gross_pnl"] - tr["slippage_cost"] - tr["entry_fee"] - tr["exit_fee"]
        assert abs(reconciled - tr["pnl"]) <= 0.15


def test_aapl_research_quote_provenance_and_rsi_consistency(client, monkeypatch):
    candles = _make_candles(base=220.0, count=90)
    async def mock_aapl(symbol="AAPL", interval="1d", range_str="1y"):
        return CandlesResponse(
            source="Yahoo Finance", symbol="AAPL", interval="1d", range=range_str,
            quote_status="last_close", market_timestamp=candles[-1].time,
            currency="USD", currency_symbol="$", timezone="America/New_York",
            count=len(candles), candles=candles,
        )
    monkeypatch.setattr(MarketDataService, "get_candles", mock_aapl)

    sig = client.get("/api/v1/signals/signals?symbol=AAPL").json()
    res = client.get("/api/v1/research/brief/AAPL").json()
    assert res["quote_status"] == "last_close"
    assert "trading at" not in res["briefing"].lower()
    assert "last completed close" in res["briefing"].lower()
    assert sig["rsi_thresholds"] == res["rsi_thresholds"] == {"oversold": 35.0, "overbought": 65.0}
    assert sig["supporting_conditions"]["rsi_interpretation"] == res["metrics"]["rsi_interpretation"]


def test_chart_intervals_15m_vs_1d_not_collapsed(client, monkeypatch):
    _candle_cache.clear()
    seen_params = []

    class FakeReply:
        def __init__(self, interval):
            step = 900 if interval == "15m" else 86400
            count = 50 if interval == "15m" else 247
            ts = [1760000000 + i * step for i in range(count)]
            self._payload = {
                "chart": {
                    "result": [{
                        "meta": {"regularMarketTime": ts[-1]},
                        "timestamp": ts,
                        "indicators": {"quote": [{
                            "open": [1800.0] * count,
                            "high": [1810.0] * count,
                            "low": [1790.0] * count,
                            "close": [1805.0] * count,
                            "volume": [1000.0] * count,
                        }]},
                    }]
                }
            }
        def raise_for_status(self):
            return None
        def json(self):
            return self._payload

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass
        async def __aenter__(self):
            return self
        async def __aexit__(self, *args):
            return False
        async def get(self, url, **kwargs):
            seen_params.append(url)
            interval = "15m" if "interval=15m" in url else "1d"
            return FakeReply(interval)

    monkeypatch.setattr(httpx, "AsyncClient", FakeClient)
    r15 = client.get("/api/v1/market/candles?symbol=INFY.NS&interval=15m&range=1y").json()
    r1d = client.get("/api/v1/market/candles?symbol=INFY.NS&interval=1d&range=1y").json()
    assert r15["interval"] == "15m" and r15["count"] == 50
    assert r15["interval_note"] and "60 days" in r15["interval_note"]
    assert r1d["interval"] == "1d" and r1d["count"] == 247
    assert any("interval=15m" in u for u in seen_params)


def test_forecast_interpretation_rule_explains_small_move():
    interp = interpret_forecast(1204.00, 1204.16, 1164.04, 1244.28, "₹")
    assert interp["strength"] == "noise"
    assert "16 paise" in interp["text"]
    assert "₹1,164.04–₹1,244.28" in interp["text"]


def test_unseen_data_challenge_no_leakage_and_practice_flag(client, monkeypatch):
    candles = _make_candles(base=200.0, count=120)
    box = {"candles": list(candles)}
    async def mock_candles(symbol="AAPL", interval="1d", range_str="1y"):
        return CandlesResponse(
            source="Yahoo Finance", symbol=symbol, interval="1d", range=range_str,
            quote_status="last_close", market_timestamp=box["candles"][-1].time,
            currency="USD", currency_symbol="$", timezone="America/New_York",
            count=len(box["candles"]), candles=box["candles"],
        )
    monkeypatch.setattr(MarketDataService, "get_candles", mock_candles)

    setup1 = client.post("/api/v1/backtest/challenge/setup", json={
        "symbol": "AAPL", "strategy": "SMA_CROSSOVER", "range": "1y", "initial_capital": 100000.0,
    }).json()
    assert setup1["is_practice"] is False

    # Mutate future unseen candles; earlier period setup MUST remain identical
    split_idx = setup1["earlier_candles_count"]
    box["candles"] = candles[:split_idx] + [c.model_copy(update={"close": c.close * 3.0}) for c in candles[split_idx:]]
    setup2 = client.post("/api/v1/backtest/challenge/setup", json={
        "symbol": "AAPL", "strategy": "SMA_CROSSOVER", "range": "1y", "initial_capital": 100000.0,
    }).json()
    assert setup2["earlier_result"] == setup1["earlier_result"]

    # Restore candles and reveal first challenge -> not practice
    box["candles"] = list(candles)
    rev1 = client.post("/api/v1/backtest/challenge/reveal", json={"challenge_id": setup1["challenge_id"]}).json()
    assert rev1["locked"] is True and rev1["is_practice"] is False
    assert "benchmark_max_drawdown_pct" in rev1["unseen_result"]

    # Revealing second attempt for same window -> labeled practice
    rev2 = client.post("/api/v1/backtest/challenge/reveal", json={"challenge_id": setup2["challenge_id"]}).json()
    assert rev2["is_practice"] is True
