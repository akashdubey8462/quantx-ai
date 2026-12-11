import math
import time
from typing import List, Dict, Any, Optional
import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from app.schemas.market_data import CandleItem
from app.schemas.prediction import StockInput, PredictionResponse, Range80
from app.services.market_calendar import next_session_for_timestamp
from app.services.market_data_service import MarketDataService
from app.services.regime_service import (
    FORECAST_INTERPRETATION_RULE,
    RANGE_80_EXPLANATION,
    classify_market_regime,
    interpret_forecast,
)

RANGE_CALIBRATION_MIN_SAMPLES = 10


class MLPredictionService:
    MODEL_VERSION = "ridge-return-v1"

    @staticmethod
    def extract_features(df: pd.DataFrame) -> pd.DataFrame:
        """Extract multi-factor quantitative features without lookahead bias."""
        features = pd.DataFrame(index=df.index)
        close = df["close"]
        high = df["high"]
        low = df["low"]
        vol = df["volume"]

        features["return_1"] = close.pct_change(1)
        features["return_5"] = close.pct_change(5)
        features["volatility"] = (high - low) / (close + 1e-9)
        features["ma_5_ratio"] = close / (close.rolling(5).mean() + 1e-9)
        features["ma_10_ratio"] = close / (close.rolling(10).mean() + 1e-9)
        features["volume_ratio"] = vol / (vol.rolling(10).mean() + 1e-9)

        # Upper and lower shadows (wick momentum)
        upper_wick = high - df[["open", "close"]].max(axis=1)
        lower_wick = df[["open", "close"]].min(axis=1) - low
        features["wick_skew"] = (lower_wick - upper_wick) / (high - low + 1e-9)

        return features

    @classmethod
    def train_and_predict(cls, candles: List[CandleItem], target_horizon: int = 1) -> Dict[str, Any]:
        """Walk-forward chronological fitting on the asset's actual historical series."""
        if len(candles) < 30:
            return {"error": "Insufficient historical candles for machine learning inference (minimum 30 required)."}

        df = pd.DataFrame([{
            "time": c.time,
            "open": c.open,
            "high": c.high,
            "low": c.low,
            "close": c.close,
            "volume": c.volume,
        } for c in candles])
        df = df.sort_values("time").reset_index(drop=True)

        features = cls.extract_features(df)
        if target_horizon < 1:
            raise ValueError("target_horizon must be positive")
        next_close = df["close"].shift(-target_horizon)
        target = (next_close / df["close"] - 1).rename("return_target")
        combined = pd.concat([features, target], axis=1).replace([np.inf, -np.inf], np.nan).dropna()
        if len(combined) < 20 or not np.isfinite(features.iloc[-1]).all():
            return {"error": "Insufficient valid samples after feature engineering."}

        X = combined.drop(columns="return_target")
        y = combined["return_target"]
        split = int(len(X) * 0.8)
        # Exclude labels that mature after the first validation forecast origin.
        train_end = split - target_horizon + 1
        if train_end < 2:
            return {"error": "Insufficient history for this horizon."}

        # A fixed penalty makes the method reproducible across replay sessions.
        model = make_pipeline(StandardScaler(), Ridge(alpha=100.0))
        model.fit(X.iloc[:train_end], y.iloc[:train_end])
        X_val = X.iloc[split:]
        reference = df.loc[X_val.index, "close"].to_numpy()
        actual = next_close.loc[X_val.index].to_numpy()
        val_preds = reference * (1 + model.predict(X_val))
        mae = float(np.mean(np.abs(val_preds - actual)))
        rmse = float(np.sqrt(np.mean((val_preds - actual) ** 2)))
        dir_correct = float(np.mean(np.sign(val_preds - reference) == np.sign(actual - reference)))

        # Out-of-sample conformal 80% interval computed strictly from validation errors before origin.
        abs_rel_errors = np.abs((actual - val_preds) / np.where(reference > 0, reference, 1.0))
        calibration_samples = int(len(abs_rel_errors))

        # Refit on every label already observed at this forecast origin.
        model.fit(X, y)
        predicted_return = model.predict(features.iloc[[-1]])[0]
        # Reject extreme extrapolations, which can occur when a custom candle
        # is very different from a nearly constant feature in simulated history.
        if not np.isfinite(predicted_return) or abs(predicted_return) > y.abs().max() + 1e-9:
            return {"error": "Forecast outside the observed return range."}
        current_close = float(df["close"].iloc[-1])
        predicted_price = float(current_close * (1 + predicted_return))
        if not np.isfinite(predicted_price) or round(predicted_price, 2) <= 0:
            return {"error": "No positive price forecast available."}

        change_pct = ((predicted_price - current_close) / current_close) * 100.0

        range_calibrated = calibration_samples >= RANGE_CALIBRATION_MIN_SAMPLES
        if range_calibrated:
            rank = min(calibration_samples, int(math.ceil(0.80 * (calibration_samples + 1))))
            q80 = float(np.sort(abs_rel_errors)[rank - 1])
            margin = current_close * q80
            range_low: Optional[float] = round(max(0.01, predicted_price - margin), 2)
            range_high: Optional[float] = round(predicted_price + margin, 2)
            range_note = f"Estimated from {calibration_samples} past out-of-sample forecast errors."
        else:
            range_low = None
            range_high = None
            range_note = (
                f"Range still being calibrated ({calibration_samples} of "
                f"{RANGE_CALIBRATION_MIN_SAMPLES} out-of-sample errors available)."
            )

        ordered_candles = [candles[idx] for idx in np.argsort([c.time for c in candles])]
        regime_info = classify_market_regime(ordered_candles)

        # Feature importances / coefficients
        feature_weights = {
            col: round(float(coef), 4)
            for col, coef in zip(X.columns, model.named_steps["ridge"].coef_)
        }

        return {
            "current_price": round(current_close, 2),
            "predicted_price": round(predicted_price, 2),
            "expected_change_percent": round(change_pct, 2),
            "mae": round(mae, 2),
            "rmse": round(rmse, 2),
            "validation_count": calibration_samples,
            "directional_accuracy": round(dir_correct * 100.0, 1),
            "uncertainty_lower": round(predicted_price - (1.96 * rmse), 2),
            "uncertainty_upper": round(predicted_price + (1.96 * rmse), 2),
            "range_low": range_low,
            "range_high": range_high,
            "range_calibrated": range_calibrated,
            "calibration_samples": calibration_samples,
            "range_note": range_note,
            "regime": regime_info["regime"],
            "regime_reason": regime_info["reason"],
            "contributing_factors": feature_weights,
        }

    @classmethod
    async def predict_for_input(cls, input_data: StockInput) -> PredictionResponse:
        symbol = input_data.symbol or "BTCUSDT"
        meta = MarketDataService.get_asset_meta(symbol)
        current_close = input_data.close

        # Fetch recent historical candles to provide authentic feature context
        candles_res = await MarketDataService.get_candles(symbol=symbol, interval="1d", range_str="1y")
        candles = candles_res.candles

        # Auto-sanitize high and low if user mistakenly inverts
        valid_high = max(input_data.high, input_data.low)
        valid_low = min(input_data.high, input_data.low)

        # Append incoming test candle to history
        sim_candle = CandleItem(
            time=int(time.time()),
            open=input_data.open,
            high=valid_high,
            low=valid_low,
            close=current_close,
            volume=input_data.volume if input_data.volume is not None else 10000.0
        )
        if input_data.as_of is not None:
            sim_candle.time = input_data.as_of
            candles = [c for c in candles if c.time < input_data.as_of]
        extended_candles = candles + [sim_candle]

        ml_result = cls.train_and_predict(extended_candles)
        if "error" in ml_result or ml_result.get("predicted_price") is None:
            # Fallback to momentum inference if history is too brief or scenario is out of range
            return_rate = (current_close - input_data.open) / (input_data.open if input_data.open > 0 else 1.0)
            proj_return = max(-0.04, min(0.04, return_rate * 0.45 + 0.001))
            predicted_price = round(current_close * (1.0 + proj_return), 2)
            change_pct = round(((predicted_price - current_close) / current_close) * 100.0, 2)
            rmse = round(current_close * 0.015, 2)
            confidence = 80.0
            factors = {"momentum": round(return_rate, 4)}
            regime_info = classify_market_regime(sorted(extended_candles, key=lambda c: c.time))
            range_80 = Range80(
                low=None,
                high=None,
                calibrated=False,
                calibration_samples=0,
                min_samples_required=RANGE_CALIBRATION_MIN_SAMPLES,
                note="Range still being calibrated (insufficient valid out-of-sample history).",
            )
        else:
            predicted_price = ml_result["predicted_price"]
            change_pct = ml_result["expected_change_percent"]
            rmse = ml_result["rmse"]
            dir_acc = ml_result.get("directional_accuracy", 75.0)
            # Legacy field retained for older API clients; UI displays measured hit rate.
            confidence = round(float(np.clip(dir_acc + (abs(change_pct) * 2.0), 65.0, 94.5)), 1)
            factors = ml_result["contributing_factors"]
            regime_info = {
                "regime": ml_result["regime"],
                "reason": ml_result["regime_reason"],
            }
            range_80 = Range80(
                low=ml_result["range_low"],
                high=ml_result["range_high"],
                calibrated=ml_result["range_calibrated"],
                calibration_samples=ml_result["calibration_samples"],
                min_samples_required=RANGE_CALIBRATION_MIN_SAMPLES,
                note=ml_result["range_note"],
            )

        # Signal rules based on statistical threshold (0.8% anticipated movement)
        if predicted_price > current_close * 1.008:
            signal = "BUY"
        elif predicted_price < current_close * 0.992:
            signal = "SELL"
        else:
            signal = "HOLD"

        interp = interpret_forecast(
            current_price=round(current_close, 2),
            predicted_price=round(predicted_price, 2),
            range_low=range_80.low if range_80.calibrated else None,
            range_high=range_80.high if range_80.calibrated else None,
            currency_symbol=meta["currency_symbol"],
        )

        return PredictionResponse(
            symbol=symbol,
            currency=meta["currency"],
            currency_symbol=meta["currency_symbol"],
            timezone=meta["timezone"],
            target_session=next_session_for_timestamp(symbol, sim_candle.time),
            current_price=round(current_close, 2),
            predicted_price=round(predicted_price, 2),
            move_amount=interp["move_amount"],
            expected_change_percent=round(change_pct, 2),
            signal=signal,
            confidence=confidence,
            timestamp=int(time.time()),
            horizon="next_candle",
            model_name="Momentum fallback" if "error" in ml_result else cls.MODEL_VERSION,
            directional_accuracy=ml_result.get("directional_accuracy"),
            validation_count=ml_result.get("validation_count", 0),
            history_source=candles_res.source,
            quote_status=candles_res.quote_status,
            market_timestamp=candles_res.market_timestamp or sim_candle.time,
            as_of=sim_candle.time,
            regime=regime_info["regime"],
            regime_reason=regime_info["reason"],
            range_80=range_80,
            interpretation=interp["text"],
            interpretation_rule=FORECAST_INTERPRETATION_RULE,
            range_explanation=RANGE_80_EXPLANATION,
            uncertainty_range={
                "lower": range_80.low if range_80.low is not None else round(predicted_price - (1.96 * rmse), 2),
                "upper": range_80.high if range_80.high is not None else round(predicted_price + (1.96 * rmse), 2),
            },
            contributing_factors=factors,
        )
