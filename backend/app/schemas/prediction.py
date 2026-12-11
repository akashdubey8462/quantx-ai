from typing import Optional, Dict, Any
from pydantic import BaseModel, Field


class StockInput(BaseModel):
    as_of: Optional[int] = Field(default=None, gt=0)
    open: float = Field(gt=0, allow_inf_nan=False)
    high: float = Field(gt=0, allow_inf_nan=False)
    low: float = Field(gt=0, allow_inf_nan=False)
    close: float = Field(gt=0, allow_inf_nan=False)
    volume: Optional[float] = Field(default=None, ge=0, allow_inf_nan=False)
    symbol: Optional[str] = "BTCUSDT"


class Range80(BaseModel):
    low: Optional[float] = None
    high: Optional[float] = None
    calibrated: bool = False
    calibration_samples: int = 0
    min_samples_required: int = 10
    method: str = "conformal_oos_80"
    note: str = ""


class PredictionResponse(BaseModel):
    symbol: str
    currency: str = "USD"
    currency_symbol: str = "$"
    timezone: str = "UTC"
    target_session: Optional[str] = None
    current_price: float
    predicted_price: float
    move_amount: float = 0.0
    expected_change_percent: float
    signal: str  # BUY, SELL, HOLD
    confidence: float
    timestamp: int
    horizon: str = "next_candle"
    model_name: str = "ridge-return-v1"
    directional_accuracy: Optional[float] = None
    validation_count: int = 0
    history_source: Optional[str] = None
    quote_status: str = "last_close"
    market_timestamp: Optional[int] = None
    as_of: Optional[int] = None
    regime: Optional[str] = None
    regime_reason: Optional[str] = None
    range_80: Optional[Range80] = None
    interpretation: Optional[str] = None
    interpretation_rule: Optional[str] = None
    range_explanation: Optional[str] = None
    uncertainty_range: Optional[Dict[str, float]] = None
    contributing_factors: Optional[Dict[str, Any]] = None
