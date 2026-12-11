from datetime import datetime
from typing import Dict, Any
from zoneinfo import ZoneInfo

from app.services.market_data_service import MarketDataService
from app.services.technical_analysis_service import (
    RSI_OVERBOUGHT,
    RSI_OVERSOLD,
    TechnicalAnalysisService,
)
from app.services.ml_prediction_service import MLPredictionService
from app.services.signal_service import SignalService
from app.services.regime_service import interpret_forecast


def _format_market_stamp(ts: int | None, tz_name: str) -> str:
    if not ts:
        return "timestamp unavailable"
    dt = datetime.fromtimestamp(ts, ZoneInfo(tz_name))
    return dt.strftime("%Y-%m-%d %H:%M %Z")


def _quote_phrase(status: str, source: str, ts_label: str, price_str: str) -> str:
    if status == "live":
        return f"Live quote ({source}, {ts_label}): {price_str}"
    if status == "delayed":
        return f"Delayed quote ({source}, {ts_label}): {price_str}"
    if status == "simulated":
        return f"Simulated fallback price ({ts_label}): {price_str} (live/historical provider unavailable)"
    return f"Last completed close ({source}, {ts_label}): {price_str} (live feed unavailable or market closed)"


class ResearchAssistantService:
    @classmethod
    async def generate_market_brief(cls, symbol: str = "BTCUSDT") -> Dict[str, Any]:
        """Synthesizes technical, quantitative, and predictive data into a factual research briefing."""
        symbol = symbol.upper()
        candles_res = await MarketDataService.get_candles(symbol=symbol, interval="1d", range_str="1y")
        candles = candles_res.candles
        if not candles:
            return {"error": f"No market history available for {symbol}"}

        meta = MarketDataService.get_asset_meta(symbol)
        sym_cur = meta["currency_symbol"]
        latest = candles[-1]
        summary = candles_res.summary
        period_lowest = summary.lowest if summary else min(c.low for c in candles)
        period_highest = summary.highest if summary else max(c.high for c in candles)
        change_pct = (
            summary.change_percent
            if summary
            else (((latest.close - latest.open) / latest.open * 100.0) if latest.open > 0 else 0.0)
        )

        indicators = TechnicalAnalysisService.calculate_indicators(candles)
        rsi_val = indicators.get("rsi_14", [{}])[-1].get("value", 50.0)
        macd_val = indicators.get("macd", [{}])[-1]
        sma50_val = indicators.get("sma_50", [{}])[-1].get("value", latest.close)

        signal_res = await SignalService.generate_signal(symbol)
        ml_res = MLPredictionService.train_and_predict(candles)

        trend_status = "Above 50-day SMA (uptrend)" if latest.close > sma50_val else "Below 50-day SMA (downtrend)"
        rsi_condition = TechnicalAnalysisService.interpret_rsi(rsi_val)

        pred_price = ml_res.get("predicted_price", latest.close)
        r_low = ml_res.get("range_low") if ml_res.get("range_calibrated") else None
        r_high = ml_res.get("range_high") if ml_res.get("range_calibrated") else None
        interp = interpret_forecast(latest.close, pred_price, r_low, r_high, sym_cur)

        ts_label = _format_market_stamp(candles_res.market_timestamp or latest.time, meta["timezone"])
        quote_line = _quote_phrase(
            candles_res.quote_status,
            candles_res.source,
            ts_label,
            f"{sym_cur}{latest.close:,.2f}",
        )
        range_clause = (
            f"80% range {sym_cur}{r_low:,.2f}–{sym_cur}{r_high:,.2f}"
            if r_low is not None and r_high is not None
            else (ml_res.get("range_note") or "80% range calibrating")
        )

        briefing_text = (
            f"**Executive Market Brief for {symbol} ({meta['currency']}):**\n\n"
            f"- **Quote & Provenance**: {quote_line}. Period span: {sym_cur}{period_lowest:,.2f}–{sym_cur}{period_highest:,.2f}.\n"
            f"- **Macro Trend**: {trend_status} ({sym_cur}{sma50_val:,.2f}) under {ml_res.get('regime', 'Sideways')} conditions.\n"
            f"- **Momentum (RSI thresholds: Oversold < {int(RSI_OVERSOLD)}, Overbought > {int(RSI_OVERBOUGHT)})**: "
            f"14-day RSI is {rsi_val:.1f} ({rsi_condition}). MACD histogram is {macd_val.get('histogram', 0):+.2f}.\n"
            f"- **Quantitative Forecast**: Ridge model projects {sym_cur}{pred_price:,.2f} "
            f"({ml_res.get('expected_change_percent', 0.0):+.2f}%) ({range_clause}).\n"
            f"- **Meaningfulness Check**: {interp['text']}\n"
            f"- **Composite Rule Signal**: {signal_res.signal} under {signal_res.risk_level} risk conditions."
        )

        return {
            "symbol": symbol,
            "currency": meta["currency"],
            "currency_symbol": sym_cur,
            "timezone": meta["timezone"],
            "quote_source": candles_res.source,
            "quote_status": candles_res.quote_status,
            "market_timestamp": candles_res.market_timestamp or latest.time,
            "rsi_thresholds": {"oversold": RSI_OVERSOLD, "overbought": RSI_OVERBOUGHT},
            "briefing": briefing_text,
            "metrics": {
                "latest_close": latest.close,
                "change_percent": round(change_pct, 2),
                "rsi_14": rsi_val,
                "rsi_interpretation": rsi_condition,
                "trend": trend_status,
                "target_price": pred_price,
                "range_low": r_low,
                "range_high": r_high,
                "interpretation": interp["text"],
                "signal": signal_res.signal,
                "confidence": signal_res.confidence,
                "risk_level": signal_res.risk_level,
            },
            "disclaimer": "Analytical market intelligence for educational simulation only. Not financial advice.",
        }
