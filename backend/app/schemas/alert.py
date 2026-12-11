from typing import Optional
from datetime import datetime
from pydantic import BaseModel, Field, ConfigDict


class AlertCreate(BaseModel):
    symbol: str
    alert_type: str = Field(default="PRICE_TARGET", pattern="^(PRICE_TARGET|PCT_CHANGE)$")
    target_value: float
    condition: str = Field(default="ABOVE", pattern="^(ABOVE|BELOW)$")
    note: Optional[str] = None


class AlertResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    symbol: str
    alert_type: str
    target_value: float
    condition: str
    is_active: bool
    is_triggered: bool
    triggered_at: Optional[int]
    note: Optional[str]
    created_at: datetime
