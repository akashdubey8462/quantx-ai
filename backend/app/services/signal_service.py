import time
from app.schemas.signal import SignalResponse
from app.services.market_data_service import MarketDataService
from app.services.technical_analysis_service import (
    RSI_OVERBOUGHT,
    RSI_OVERSOLD,
    TechnicalAnalysisService,
)
from app.services.ml_prediction_service import MLPredictionService
from app.services.regime_service import interpret_forecast


class SignalService:
    @classmethod
    async def generate_signal(cls, symbol: str = "BTCUSDT") -> SignalResponse:
        meta = MarketDataService.get_asset_meta(symbol)
        candles_res = await MarketDataService.get_candles(symbol=symbol, interval="1d", range_str="1y")
        candles = candles_res.candles
        if not candles:
            return SignalResponse(
                symbol=symbol,
                currency=meta["currency"],
                currency_symbol=meta["currency_symbol"],
                timezone=meta["timezone"],
                quote_source=candles_res.source,
                quote_status=candles_res.quote_status,
                market_timestamp=candles_res.market_timestamp,
                signal="HOLD",
                reference_price=0.0,
                confidence=50.0,
                strategy="Multi-Factor Trend & ML Ensemble",
                supporting_conditions={"status": "No market data available"},
                risk_level="High",
                timestamp=int(time.time()),
            )

        latest_candle = candles[-1]
        current_price = latest_candle.close

        # 1. Technical Analysis evaluation (shared RSI thresholds across Signals & Research)
        indicators = TechnicalAnalysisService.calculate_indicators(candles)
        rsi_list = indicators.get("rsi_14", [])
        current_rsi = rsi_list[-1]["value"] if rsi_list else 50.0

        macd_list = indicators.get("macd", [])
        current_macd = macd_list[-1] if macd_list else {"macd": 0, "signal": 0, "histogram": 0}

        sma20_list = indicators.get("sma_20", [])
        current_sma20 = sma20_list[-1]["value"] if sma20_list else current_price

        # 2. Machine Learning evaluation
        ml_res = MLPredictionService.train_and_predict(candles)
        pred_price = ml_res.get("predicted_price", current_price)
        exp_change = ml_res.get("expected_change_percent", 0.0)
        range_low = ml_res.get("range_low") if ml_res.get("range_calibrated") else None
        range_high = ml_res.get("range_high") if ml_res.get("range_calibrated") else None
        interp = interpret_forecast(current_price, pred_price, range_low, range_high, meta["currency_symbol"])

        # 3. Multi-Factor Scoring
        bull_score = 0
        bear_score = 0
        reasons = []

        # RSI conditions (same thresholds as TechnicalAnalysisService & ResearchAssistantService)
        rsi_label = TechnicalAnalysisService.interpret_rsi(current_rsi)
        if current_rsi < RSI_OVERSOLD:
            bull_score += 2
            reasons.append(f"RSI(14) = {current_rsi} -> {rsi_label}")
        elif current_rsi > RSI_OVERBOUGHT:
            bear_score += 2
            reasons.append(f"RSI(14) = {current_rsi} -> {rsi_label}")
        else:
            reasons.append(f"RSI(14) = {current_rsi} -> {rsi_label}")

        # MACD conditions
        if current_macd["macd"] > current_macd["signal"]:
            bull_score += 1.5
            reasons.append("MACD line above signal line (bullish momentum)")
        else:
            bear_score += 1.5
            reasons.append("MACD line below signal line (bearish momentum)")

        # Trend (SMA 20)
        if current_price > current_sma20:
            bull_score += 1
            reasons.append("Price above 20-day Simple Moving Average")
        else:
            bear_score += 1
            reasons.append("Price below 20-day Simple Moving Average")

        # ML Forecast
        sym_cur = meta["currency_symbol"]
        if exp_change > 0.8:
            bull_score += 2.5
            reasons.append(f"ML Model forecasts +{exp_change}% rise to {sym_cur}{pred_price:,.2f}")
        elif exp_change < -0.8:
            bear_score += 2.5
            reasons.append(f"ML Model forecasts {exp_change}% drop to {sym_cur}{pred_price:,.2f}")

        # Final Signal Determination
        if bull_score > bear_score + 1.5:
            signal = "BUY"
            confidence = min(92.0, 70.0 + (bull_score * 3.0))
            risk_level = "Moderate" if current_rsi < RSI_OVERBOUGHT else "High"
        elif bear_score > bull_score + 1.5:
            signal = "SELL"
            confidence = min(92.0, 70.0 + (bear_score * 3.0))
            risk_level = "Moderate" if current_rsi > RSI_OVERSOLD else "High"
        else:
            signal = "HOLD"
            confidence = 72.0
            risk_level = "Low"
            reasons.append("Indicators show balanced consolidation / neutral momentum")

        return SignalResponse(
            symbol=symbol,
            currency=meta["currency"],
            currency_symbol=meta["currency_symbol"],
            timezone=meta["timezone"],
            quote_source=candles_res.source,
            quote_status=candles_res.quote_status,
            market_timestamp=candles_res.market_timestamp or latest_candle.time,
            signal=signal,
            reference_price=round(current_price, 2),
            predicted_price=round(pred_price, 2),
            expected_change_percent=round(exp_change, 2),
            range_low=range_low,
            range_high=range_high,
            interpretation=interp["text"],
            rsi_thresholds={"oversold": RSI_OVERSOLD, "overbought": RSI_OVERBOUGHT},
            confidence=round(confidence, 1),
            strategy="Multi-Factor Trend & ML Ensemble",
            supporting_conditions={
                "rsi_14": current_rsi,
                "rsi_interpretation": rsi_label,
                "macd_histogram": current_macd["histogram"],
                "sma_20": current_sma20,
                "bull_score": bull_score,
                "bear_score": bear_score,
                "factors": reasons,
            },
            risk_level=risk_level,
            timestamp=int(time.time()),
        )
