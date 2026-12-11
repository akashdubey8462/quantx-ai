import pytest


def test_root_and_health(client):
    res = client.get("/")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "online"
    assert "QUANTX AI" in data["service"]

    health_res = client.get("/api/v1/health/")
    assert health_res.status_code == 200
    assert health_res.json()["database"] == "connected"


def test_market_symbols_and_candles(client):
    # Test symbols
    res = client.get("/api/v1/market/symbols")
    assert res.status_code == 200
    symbols = res.json()
    assert len(symbols) >= 7
    assert any(s["symbol"] == "BTCUSDT" for s in symbols)

    # Test candles
    candles_res = client.get("/api/v1/market/candles?symbol=BTCUSDT&interval=1d&range=1mo")
    assert candles_res.status_code == 200
    c_data = candles_res.json()
    assert c_data["symbol"] == "BTCUSDT"
    assert len(c_data["candles"]) > 0
    assert c_data["summary"] is not None
    assert c_data["summary"]["close"] > 0


def test_technical_indicators(client):
    res = client.get("/api/v1/technical/indicators?symbol=BTCUSDT&interval=1d&range=3mo")
    assert res.status_code == 200
    data = res.json()
    indicators = data["indicators"]
    assert "sma_20" in indicators
    assert "rsi_14" in indicators
    assert "macd" in indicators
    assert "bbands" in indicators


def test_prediction_endpoint(client):
    payload = {
        "open": 64000.0,
        "high": 65500.0,
        "low": 63800.0,
        "close": 65200.0,
        "volume": 25000.0,
        "symbol": "BTCUSDT"
    }
    res = client.post("/api/v1/predictions/predict", json=payload)
    assert res.status_code == 200
    pred = res.json()
    assert pred["symbol"] == "BTCUSDT"
    assert pred["predicted_price"] > 0
    assert pred["signal"] in ["BUY", "SELL", "HOLD"]
    assert 60.0 <= pred["confidence"] <= 98.0
    assert pred["uncertainty_range"] is not None


def test_trading_signal(client):
    res = client.get("/api/v1/signals/signals?symbol=BTCUSDT")
    assert res.status_code == 200
    sig = res.json()
    assert sig["signal"] in ["BUY", "SELL", "HOLD"]
    assert sig["confidence"] > 50.0
    assert sig["supporting_conditions"] is not None


def test_paper_trading_lifecycle(client):
    # 1. Reset account to clean starting slate
    reset_res = client.post("/api/v1/paper/reset")
    assert reset_res.status_code == 200
    acc = reset_res.json()
    assert acc["available_balance"] == 100000.0
    assert acc["invested_capital"] == 0.0

    # 2. Attempt invalid sell when holding no assets (should be rejected with 400)
    invalid_sell = {
        "symbol": "BTCUSDT",
        "side": "SELL",
        "order_type": "MARKET",
        "quantity": 1.0
    }
    fail_res = client.post("/api/v1/paper/orders", json=invalid_sell)
    assert fail_res.status_code == 400

    # 3. Place valid BUY order
    valid_buy = {
        "symbol": "BTCUSDT",
        "side": "BUY",
        "order_type": "MARKET",
        "quantity": 0.5
    }
    buy_res = client.post("/api/v1/paper/orders", json=valid_buy)
    assert buy_res.status_code == 200
    order_data = buy_res.json()
    assert order_data["status"] == "FILLED"
    assert order_data["filled_quantity"] == 0.5
    assert order_data["fee"] > 0

    # 4. Verify balance was deducted
    acc_res = client.get("/api/v1/paper/account")
    assert acc_res.status_code == 200
    acc_after = acc_res.json()
    assert acc_after["available_balance"] < 100000.0
    assert acc_after["positions_count"] == 1

    # 5. Check position mark-to-market
    pos_res = client.get("/api/v1/paper/positions")
    assert pos_res.status_code == 200
    positions = pos_res.json()
    assert len(positions) == 1
    assert positions[0]["symbol"] == "BTCUSDT"
    assert positions[0]["quantity"] == 0.5

    # 6. Execute SELL order to close half of position
    partial_sell = {
        "symbol": "BTCUSDT",
        "side": "SELL",
        "order_type": "MARKET",
        "quantity": 0.25
    }
    sell_res = client.post("/api/v1/paper/orders", json=partial_sell)
    assert sell_res.status_code == 200

    # Remaining position should now be 0.25
    pos_res2 = client.get("/api/v1/paper/positions")
    assert pos_res2.status_code == 200
    assert round(pos_res2.json()[0]["quantity"], 2) == 0.25


def test_backtesting_engine(client):
    payload = {
        "symbol": "BTCUSDT",
        "strategy": "SMA_CROSSOVER",
        "interval": "1d",
        "range": "6mo",
        "initial_capital": 100000.0
    }
    res = client.post("/api/v1/backtest/run", json=payload)
    assert res.status_code == 200
    bt = res.json()
    assert bt["strategy_name"] == "SMA_CROSSOVER"
    assert bt["initial_capital"] == 100000.0
    assert len(bt["equity_curve"]) > 0
    assert 0.0 <= bt["win_rate_pct"] <= 100.0
    assert bt["max_drawdown_pct"] >= 0.0


def test_portfolio_analytics(client):
    res = client.get("/api/v1/portfolio/analytics")
    assert res.status_code == 200
    data = res.json()
    assert data["total_portfolio_value"] > 0
    assert len(data["allocations"]) >= 1
    # Check that allocations sum approximately to 100%
    total_pct = sum(a["percentage"] for a in data["allocations"])
    assert 99.0 <= total_pct <= 101.0


def test_alerts_management(client):
    create_payload = {
        "symbol": "BTCUSDT",
        "alert_type": "PRICE_TARGET",
        "target_value": 75000.0,
        "condition": "ABOVE",
        "note": "Take profit target"
    }
    res = client.post("/api/v1/alerts/", json=create_payload)
    assert res.status_code == 200
    created = res.json()
    assert created["symbol"] == "BTCUSDT"
    assert created["is_active"] is True

    # List alerts
    list_res = client.get("/api/v1/alerts/?symbol=BTCUSDT")
    assert list_res.status_code == 200
    assert len(list_res.json()) >= 1


def test_ai_market_research_assistant(client):
    res = client.get("/api/v1/research/brief/BTCUSDT")
    assert res.status_code == 200
    data = res.json()
    assert "briefing" in data
    assert "metrics" in data
    assert data["symbol"] == "BTCUSDT"
