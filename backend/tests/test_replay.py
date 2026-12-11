from concurrent.futures import ThreadPoolExecutor

from app.schemas.market_data import CandleItem
from app.services.ml_prediction_service import MLPredictionService
from app.services.regime_service import REGIME_GROUPS
from app.services.replay_service import (
    cents,
    day,
    forecast_at,
    forecast_snapshot_at,
    generate_ledger,
    get_book,
)

URL = "/api/v1/replay"


def test_regenerated_ledger_and_scores():
    book = get_book()
    generated = generate_ledger()
    assert generated["forecast_cents"] == book.forecasts
    assert generated["range_low_cents"] == book.range_lows
    assert generated["range_high_cents"] == book.range_highs
    assert generated["regimes"] == book.regimes
    assert len(book.forecasts) == 100

    # Independently recalculate scorecard metrics from saved records and compare against API summary.
    for group in REGIME_GROUPS:
        origins = [
            o for o in sorted(book.forecasts)
            if group == "All" or book.regimes[o] == group
        ]
        m_errs, b_errs, hits, total = [], [], 0, 0
        for o in origins:
            i = book.index[o]
            actual = cents(book.history[i + 1].close)
            baseline = cents(book.history[i].close)
            pred = book.forecasts[o]
            m_errs.append(abs(pred - actual))
            b_errs.append(abs(baseline - actual))
            low_c, high_c = book.range_lows[o], book.range_highs[o]
            if low_c is not None and high_c is not None:
                total += 1
                hits += int(low_c <= actual <= high_c)

        reported = book.summary["groups"][group]
        assert reported["sessions"] == len(origins)
        if origins:
            assert reported["model_mae"] == round(sum(m_errs) / (100 * len(origins)), 4)
            assert reported["baseline_mae"] == round(sum(b_errs) / (100 * len(origins)), 4)
            assert reported["wins"] == sum(m < b for m, b in zip(m_errs, b_errs))
            assert reported["coverage_hits"] == hits
            assert reported["coverage_total"] == total
            worst = origins[max(range(len(origins)), key=lambda idx: m_errs[idx])]
            assert reported["worst_origin"] == worst


def test_later_prices_cannot_change_forecast_range_or_regime():
    book = get_book()
    origin_date = min(book.forecasts)
    i = book.index[origin_date]
    shifted = book.history[:i + 1] + [
        c.model_copy(update={"close": c.close * 2.5, "high": c.high * 2.5, "low": c.low * 2.5})
        for c in book.history[i + 1:]
    ]
    snap = forecast_snapshot_at(shifted, i)
    assert snap["forecast_cents"] == book.forecasts[origin_date]
    assert snap["range_low_cents"] == book.range_lows[origin_date]
    assert snap["range_high_cents"] == book.range_highs[origin_date]
    assert snap["regime"] == book.regimes[origin_date]
    assert forecast_at(shifted, i) == book.forecasts[day(book.history[i])]


def test_insufficient_history_calibrating_range():
    # Fewer than 30 candles cannot fit ML model
    short = get_book().history[:25]
    assert "error" in MLPredictionService.train_and_predict(short)

    # 32 candles gives < 5 validation samples, so range stays uncalibrated
    borderline = get_book().history[:32]
    res = MLPredictionService.train_and_predict(borderline)
    assert "error" not in res
    assert res["range_calibrated"] is False
    assert res["range_low"] is None and res["range_high"] is None
    assert "calibrat" in res["range_note"].lower()


def test_round_hides_outcome_and_range_until_guess(client):
    summary = client.get(URL + "/scorecard").json()
    assert set(summary["groups"]) == set(REGIME_GROUPS)
    origin = summary["origins"][0]
    created = client.post(URL + "/rounds", json={"origin": origin})
    assert created.status_code == 201
    row = created.json()
    path = URL + "/rounds/" + row["id"]
    assert set(row) == {"id", "origin", "target", "regime", "currency", "currency_symbol", "candles", "symbol", "model", "result"}
    assert row["result"] is None and len(row["candles"]) == 30
    assert max(c["time"] for c in row["candles"]) == origin
    assert client.get(path).json() == row

    guess = row["candles"][-1]["close"]
    response = client.post(path + "/guess", json={"price": guess})
    assert response.status_code == 200
    revealed = response.json()
    result = revealed["result"]
    assert result["candle"]["time"] == summary["first_target"]
    assert result["quantx_range"] is not None
    assert result["quantx_range"]["low"] < result["quantx_range"]["high"]
    scores = {s["name"]: s for s in result["scores"]}
    assert scores["Previous close"]["error"] == scores["You"]["error"]
    assert abs(cents(result["candle"]["close"]) - cents(guess)) == cents(scores["You"]["error"])
    assert client.post(path + "/guess", json={"price": guess}).json() == revealed
    assert client.post(path + "/guess", json={"price": guess + 1}).status_code == 409
    assert client.get(path).json() == revealed


def test_competing_guesses(client):
    row = client.post(URL + "/rounds", json={}).json()
    path = URL + "/rounds/" + row["id"] + "/guess"
    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = list(pool.map(lambda price: client.post(path, json={"price": price}).status_code,
                                 (212, 213)))
    assert sorted(statuses) == [200, 409]


def test_invalid_sessions_and_prices(client):
    assert client.post(URL + "/rounds", json={"origin": "2025-12-14"}).status_code == 422
    assert client.get(URL + "/rounds/missing").status_code == 404
    row = client.post(URL + "/rounds", json={}).json()
    path = URL + "/rounds/" + row["id"]
    for price in (0, -1, "NaN", "200.001"):
        assert client.post(path + "/guess", json={"price": price}).status_code == 422
    assert client.get(path).json()["result"] is None


def test_terminal_honors_original_candle_time(client, monkeypatch):
    from app.schemas.market_data import CandlesResponse
    from app.services.market_data_service import MarketDataService

    book = get_book()
    i = book.index[min(book.forecasts)]
    candle = book.history[i]
    async def history(**kwargs):
        return CandlesResponse(symbol="AAPL", interval="1d", range="1y",
                               count=len(book.history), candles=book.history, source="Test snapshot")
    monkeypatch.setattr(MarketDataService, "get_candles", history)
    payload = candle.model_dump(exclude={"time"})
    payload.update(symbol="AAPL", as_of=candle.time)
    prediction = client.post("/api/v1/predictions/predict", json=payload).json()
    assert cents(prediction["predicted_price"]) == book.forecasts[day(candle)]
    assert prediction["model_name"] == MLPredictionService.MODEL_VERSION
    assert prediction["validation_count"] > 0
    assert prediction["history_source"] == "Test snapshot"
    assert prediction["currency"] == "USD"
    assert prediction["range_80"]["calibrated"] is True
    assert cents(prediction["range_80"]["low"]) == book.range_lows[day(candle)]
    assert cents(prediction["range_80"]["high"]) == book.range_highs[day(candle)]
    assert prediction["regime"] == book.regimes[day(candle)]


def test_extreme_scenario_uses_labeled_fallback(client, monkeypatch):
    import numpy as np
    from sklearn.linear_model import Ridge
    from app.schemas.market_data import CandlesResponse
    from app.services.market_data_service import MarketDataService

    rows = get_book().history
    async def history(**kwargs):
        return CandlesResponse(symbol="AAPL", interval="1d", range="1y",
                               count=len(rows), candles=rows, source="Test snapshot")
    monkeypatch.setattr(MarketDataService, "get_candles", history)
    monkeypatch.setattr(Ridge, "predict", lambda self, features: np.full(len(features), -2.0))
    response = client.post("/api/v1/predictions/predict",
                           json={"symbol": "AAPL", "open": 219, "high": 222, "low": 217, "close": 220})
    assert response.status_code == 200
    forecast = response.json()
    assert forecast["predicted_price"] > 0
    assert forecast["model_name"] == "Momentum fallback"
    assert forecast["directional_accuracy"] is None and forecast["validation_count"] == 0
    assert forecast["range_80"]["calibrated"] is False
