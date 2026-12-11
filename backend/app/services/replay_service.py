"""Build and serve single-session-ahead AAPL forecasts from the bundled daily snapshot."""
import hashlib
import json
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from functools import lru_cache
from pathlib import Path

import pandas as pd

from app.schemas.market_data import CandleItem
from app.services.ml_prediction_service import MLPredictionService
from app.services.regime_service import (
    REGIME_RULE_SUMMARY,
    build_scorecard_groups,
    classify_market_regime,
)

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "aapl.csv"
LEDGER = ROOT / "app" / "data" / "aapl-replay.json"


def cents(price):
    return int((Decimal(str(price)) * 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def read_history():
    frame = pd.read_csv(SOURCE, skiprows=[1]).rename(columns=str.lower)
    dates = pd.to_datetime(frame.pop("price"), format="%Y-%m-%d", utc=True)
    if dates.duplicated().any() or not dates.is_monotonic_increasing or frame.isna().any().any():
        raise ValueError("Expected complete daily candles sorted by unique session date")
    return [
        CandleItem(time=int(date.timestamp()), **row)
        for date, row in zip(dates, frame.to_dict("records"))
    ]


def day(candle):
    return datetime.fromtimestamp(candle.time, timezone.utc).date().isoformat()


def forecast_snapshot_at(history, origin):
    # Slicing here is essential. Every downstream calculation sees only this prefix.
    prefix = history[:origin + 1]
    result = MLPredictionService.train_and_predict(prefix)
    regime_info = classify_market_regime(prefix)
    return {
        "forecast_cents": cents(result["predicted_price"]),
        "range_low_cents": cents(result["range_low"]) if result.get("range_low") is not None else None,
        "range_high_cents": cents(result["range_high"]) if result.get("range_high") is not None else None,
        "regime": result.get("regime") or regime_info["regime"],
    }


def forecast_at(history, origin):
    return forecast_snapshot_at(history, origin)["forecast_cents"]


def source_digest():
    # Preserve the snapshot identity across Windows and Unix text checkouts.
    return hashlib.sha256(SOURCE.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def generate_ledger():
    history = read_history()
    if len(history) < 131:
        raise ValueError("Need at least 30 training candles and 100 scored sessions")
    forecasts = {}
    range_low_cents = {}
    range_high_cents = {}
    regimes = {}
    for origin in range(len(history) - 101, len(history) - 1):
        origin_date = day(history[origin])
        snap = forecast_snapshot_at(history, origin)
        forecasts[origin_date] = snap["forecast_cents"]
        range_low_cents[origin_date] = snap["range_low_cents"]
        range_high_cents[origin_date] = snap["range_high_cents"]
        regimes[origin_date] = snap["regime"]
    return {
        "source_sha256": source_digest(),
        "model_version": MLPredictionService.MODEL_VERSION,
        "forecast_cents": forecasts,
        "range_low_cents": range_low_cents,
        "range_high_cents": range_high_cents,
        "regimes": regimes,
    }


class ReplayBook:
    def __init__(self, history, ledger):
        self.history = history
        self.index = {day(c): i for i, c in enumerate(history)}
        self.forecasts = ledger["forecast_cents"]
        self.range_lows = ledger["range_low_cents"]
        self.range_highs = ledger["range_high_cents"]
        self.regimes = ledger["regimes"]
        self.model = ledger["model_version"]
        self.version = hashlib.sha256(json.dumps(ledger, sort_keys=True).encode()).hexdigest()

        model_errors, baseline_errors = {}, []
        wins = ties = 0
        records = []
        for date, forecast in self.forecasts.items():
            i = self.index[date]
            actual = cents(history[i + 1].close)
            baseline = cents(history[i].close)
            low_c = self.range_lows.get(date)
            high_c = self.range_highs.get(date)
            regime = self.regimes.get(date, "Sideways")

            model_errors[date] = abs(forecast - actual)
            baseline_error = abs(baseline - actual)
            baseline_errors.append(baseline_error)
            wins += model_errors[date] < baseline_error
            ties += model_errors[date] == baseline_error

            records.append({
                "origin": date,
                "target": day(history[i + 1]),
                "predicted": forecast / 100,
                "baseline": baseline / 100,
                "actual": actual / 100,
                "range_low": None if low_c is None else low_c / 100,
                "range_high": None if high_c is None else high_c / 100,
                "regime": regime,
            })

        n = len(self.forecasts)
        groups = build_scorecard_groups(records, currency_symbol="$", coverage_window=n)
        all_group = groups["All"]

        self.summary = {
            "symbol": "AAPL",
            "currency": "USD",
            "currency_symbol": "$",
            "sessions": n,
            "model_mae": sum(model_errors.values()) / (100 * n),
            "baseline_mae": sum(baseline_errors) / (100 * n),
            "wins": wins,
            "ties": ties,
            "first_target": day(history[self.index[min(self.forecasts)] + 1]),
            "last_target": day(history[self.index[max(self.forecasts)] + 1]),
            "worst_origin": max(model_errors, key=model_errors.get),
            "coverage_hits": all_group["coverage_hits"],
            "coverage_total": all_group["coverage_total"],
            "coverage_pct": all_group["coverage_pct"],
            "coverage_text": all_group["coverage_text"],
            "takeaway": all_group["takeaway"],
            "regime_rule": REGIME_RULE_SUMMARY,
            "groups": groups,
        }

    @staticmethod
    def candle(row):
        return {"time": day(row), **{field: cents(getattr(row, field)) / 100
                for field in ("open", "high", "low", "close")}}

    def view(self, origin, guess):
        i = self.index[origin]
        history = self.history[max(i - 29, 0):i + 1]
        next_candle = self.history[i + 1]
        payload = {
            "symbol": "AAPL",
            "currency": "USD",
            "currency_symbol": "$",
            "origin": origin,
            "target": day(next_candle),
            "regime": self.regimes.get(origin, "Sideways"),
            "model": self.model,
            "candles": [self.candle(row) for row in history],
            "result": None,
        }
        if guess is not None:
            actual = cents(next_candle.close)
            forecasts = {
                "You": guess,
                "QuantX": self.forecasts[origin],
                "Previous close": cents(self.history[i].close),
            }
            scores = sorted([
                {"name": name, "price": value / 100, "error": abs(value - actual) / 100}
                for name, value in forecasts.items()
            ], key=lambda item: item["error"])
            low_c = self.range_lows.get(origin)
            high_c = self.range_highs.get(origin)
            quantx_range = None
            if low_c is not None and high_c is not None:
                quantx_range = {
                    "low": low_c / 100,
                    "high": high_c / 100,
                    "inside": low_c <= actual <= high_c,
                }
            payload["result"] = {
                "candle": self.candle(next_candle),
                "scores": scores,
                "winners": [s["name"] for s in scores if s["error"] == scores[0]["error"]],
                "quantx_range": quantx_range,
            }
        return payload


@lru_cache(maxsize=1)
def get_book():
    ledger = json.loads(LEDGER.read_text())
    if ledger["source_sha256"] != source_digest():
        raise ValueError("Replay dataset changed. Regenerate the forecast ledger.")
    if ledger["model_version"] != MLPredictionService.MODEL_VERSION:
        raise ValueError("Replay model changed. Regenerate the forecast ledger.")
    required = ("forecast_cents", "range_low_cents", "range_high_cents", "regimes")
    if any(k not in ledger for k in required):
        raise ValueError("Replay ledger schema changed. Regenerate the forecast ledger.")
    return ReplayBook(read_history(), ledger)


if __name__ == "__main__":
    ledger = generate_ledger()
    LEDGER.parent.mkdir(exist_ok=True)
    LEDGER.write_text(json.dumps(ledger, indent=2) + "\n")
    get_book.cache_clear()
    print(json.dumps(get_book().summary, indent=2))
