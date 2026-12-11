from typing import List, Optional
from pydantic import BaseModel, ConfigDict


class CandleItem(BaseModel):
    time: int
    open: float
    high: float
    low: float
    close: float
    volume: float = 0.0


class CandleSummary(BaseModel):
    time: int
    open: float
    high: float
    low: float
    close: float
    volume: float
    change_rate: float
    change_percent: float
    amplitude: float
    highest: float
    lowest: float


class CandlesResponse(BaseModel):
    source: str = "unknown"
    symbol: str
    interval: str
    requested_interval: Optional[str] = None
    range: str
    requested_range: Optional[str] = None
    interval_note: Optional[str] = None
    quote_status: str = "last_close"
    market_timestamp: Optional[int] = None
    currency: str = "USD"
    currency_symbol: str = "$"
    timezone: str = "UTC"
    count: int
    candles: List[CandleItem]
    summary: Optional[CandleSummary] = None


class AssetResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    symbol: str
    name: str
    category: str
    icon: Optional[str] = None
    pair: str
    currency: str = "USD"
    currency_symbol: str = "$"
    exchange: Optional[str] = None
    timezone: str = "UTC"
    feed_mode: Optional[str] = None
