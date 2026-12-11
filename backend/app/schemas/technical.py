from typing import List, Dict, Any, Optional
from pydantic import BaseModel


class IndicatorRequest(BaseModel):
    symbol: str = "BTCUSDT"
    interval: str = "1d"
    range: str = "1y"
    indicators: List[str] = ["sma_5", "sma_10", "sma_20", "rsi_14", "macd", "bbands"]


class IndicatorResponse(BaseModel):
    symbol: str
    interval: str
    count: int
    indicators: Dict[str, Any]
