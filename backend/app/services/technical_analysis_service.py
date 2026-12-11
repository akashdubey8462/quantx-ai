from typing import List, Dict, Any
import numpy as np
import pandas as pd
from app.schemas.market_data import CandleItem

RSI_OVERSOLD = 35.0
RSI_OVERBOUGHT = 65.0


class TechnicalAnalysisService:
    @staticmethod
    def interpret_rsi(rsi_val: float) -> str:
        if rsi_val < RSI_OVERSOLD:
            return f"Oversold (< {int(RSI_OVERSOLD)})"
        if rsi_val > RSI_OVERBOUGHT:
            return f"Overbought (> {int(RSI_OVERBOUGHT)})"
        return f"Neutral ({int(RSI_OVERSOLD)}–{int(RSI_OVERBOUGHT)})"

    @staticmethod
    def candles_to_dataframe(candles: List[CandleItem]) -> pd.DataFrame:
        data = [{
            "time": c.time,
            "open": c.open,
            "high": c.high,
            "low": c.low,
            "close": c.close,
            "volume": c.volume,
        } for c in candles]
        df = pd.DataFrame(data)
        if not df.empty:
            df = df.sort_values("time").reset_index(drop=True)
        return df

    @classmethod
    def calculate_indicators(cls, candles: List[CandleItem]) -> Dict[str, Any]:
        df = cls.candles_to_dataframe(candles)
        if df.empty or len(df) < 15:
            return {}

        results: Dict[str, Any] = {}
        close = df["close"]
        high = df["high"]
        low = df["low"]

        # Simple Moving Averages
        for period in [5, 10, 20, 50]:
            if len(df) >= period:
                sma_series = close.rolling(period).mean()
                results[f"sma_{period}"] = [
                    {"time": int(t), "value": round(float(v), 2)}
                    for t, v in zip(df["time"], sma_series)
                    if pd.notna(v)
                ]

        # Exponential Moving Averages
        for period in [12, 26]:
            if len(df) >= period:
                ema_series = close.ewm(span=period, adjust=False).mean()
                results[f"ema_{period}"] = [
                    {"time": int(t), "value": round(float(v), 2)}
                    for t, v in zip(df["time"], ema_series)
                    if pd.notna(v)
                ]

        # RSI (14 periods)
        if len(df) >= 15:
            delta = close.diff()
            gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
            loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
            rs = gain / (loss + 1e-9)
            rsi = 100 - (100 / (1 + rs))
            results["rsi_14"] = [
                {"time": int(t), "value": round(float(v), 2)}
                for t, v in zip(df["time"], rsi)
                if pd.notna(v)
            ]

        # MACD (12, 26, 9)
        if len(df) >= 26:
            ema12 = close.ewm(span=12, adjust=False).mean()
            ema26 = close.ewm(span=26, adjust=False).mean()
            macd_line = ema12 - ema26
            signal_line = macd_line.ewm(span=9, adjust=False).mean()
            hist = macd_line - signal_line
            results["macd"] = [
                {
                    "time": int(t),
                    "macd": round(float(m), 2),
                    "signal": round(float(s), 2),
                    "histogram": round(float(h), 2),
                }
                for t, m, s, h in zip(df["time"], macd_line, signal_line, hist)
                if pd.notna(m) and pd.notna(s)
            ]

        # Bollinger Bands (20 periods, 2 std)
        if len(df) >= 20:
            sma20 = close.rolling(20).mean()
            std20 = close.rolling(20).std()
            upper = sma20 + (std20 * 2)
            lower = sma20 - (std20 * 2)
            results["bbands"] = [
                {
                    "time": int(t),
                    "middle": round(float(m), 2),
                    "upper": round(float(u), 2),
                    "lower": round(float(l), 2),
                }
                for t, m, u, l in zip(df["time"], sma20, upper, lower)
                if pd.notna(m) and pd.notna(u) and pd.notna(l)
            ]

        # Average True Range (ATR 14)
        if len(df) >= 15:
            prev_close = close.shift(1)
            tr1 = high - low
            tr2 = (high - prev_close).abs()
            tr3 = (low - prev_close).abs()
            tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
            atr = tr.rolling(14).mean()
            results["atr_14"] = [
                {"time": int(t), "value": round(float(v), 2)}
                for t, v in zip(df["time"], atr)
                if pd.notna(v)
            ]

        return results
