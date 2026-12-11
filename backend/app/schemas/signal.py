from typing import Optional, Dict, Any
from pydantic import BaseModel


class SignalResponse(BaseModel):
    symbol: str
    currency: str = "USD"
    currency_symbol: str = "$"
    timezone: str = "UTC"
    quote_source: str = "unknown"
    quote_status: str = "last_close"
    market_timestamp: Optional[int] = None
    signal: str  # BUY, SELL, HOLD
    reference_price: float
    predicted_price: Optional[float] = None
    expected_change_percent: Optional[float] = None
    range_low: Optional[float] = None
    range_high: Optional[float] = None
    interpretation: Optional[str] = None
    rsi_thresholds: Dict[str, float] = {"oversold": 35.0, "overbought": 65.0}
    confidence: float
    strategy: str
    supporting_conditions: Dict[str, Any]
    risk_level: str  # Low, Moderate, High
    timestamp: int
