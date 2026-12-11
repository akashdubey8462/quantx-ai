from typing import List, Optional
from datetime import datetime
from pydantic import BaseModel, Field, ConfigDict


class OrderCreate(BaseModel):
    symbol: str
    side: str = Field(..., pattern="^(BUY|SELL)$")
    order_type: str = Field(default="MARKET", pattern="^(MARKET|LIMIT)$")
    quantity: float = Field(..., gt=0)
    price: Optional[float] = Field(default=None, gt=0)
    reason: Optional[str] = Field(default=None, max_length=40)
    reason_note: Optional[str] = Field(default=None, max_length=200)


class OrderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    symbol: str
    side: str
    order_type: str
    quantity: float
    price: Optional[float]
    status: str
    filled_price: Optional[float]
    filled_quantity: float
    fee: float
    reason: Optional[str] = None
    reason_note: Optional[str] = None
    quote_price: Optional[float] = None
    quote_currency: Optional[str] = None
    quote_source: Optional[str] = None
    quote_status: Optional[str] = None
    quote_timestamp: Optional[int] = None
    forecast_price: Optional[float] = None
    forecast_range_low: Optional[float] = None
    forecast_range_high: Optional[float] = None
    forecast_signal: Optional[str] = None
    fx_rate_to_usd: Optional[float] = None
    fx_source: Optional[str] = None
    fx_timestamp: Optional[int] = None
    created_at: datetime


class PositionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    symbol: str
    quantity: float
    average_entry_price: float
    current_market_price: float
    market_value: float
    unrealized_pnl: float
    unrealized_pnl_pct: float
    realized_pnl: float
    asset_currency: Optional[str] = "USD"
    entry_reason: Optional[str] = None


class AccountSummaryResponse(BaseModel):
    id: int
    user_id: str
    account_currency: str = "USD"
    starting_balance: float
    available_balance: float
    invested_capital: float
    total_portfolio_value: float
    total_unrealized_pnl: float
    total_realized_pnl: float
    total_pnl: float
    total_return_pct: float
    positions_count: int
    open_orders_count: int


class ClosedJournalItem(BaseModel):
    trade_id: int
    symbol: str
    asset_currency: str = "USD"
    reason: str
    reason_label: str
    reason_note: Optional[str] = None
    quantity: float
    entry_price_usd: float
    exit_price_usd: float
    entry_asset_price: Optional[float] = None
    exit_asset_price: Optional[float] = None
    price_move_pct: float
    total_fees_usd: float
    net_pnl_usd: float
    forecast_price: Optional[float] = None
    closed_at: int


class ReasonSummaryItem(BaseModel):
    reason: str
    reason_label: str
    closed_trades: int
    wins: int
    win_rate_pct: Optional[float] = None
    total_net_pnl_usd: float
    avg_net_pnl_usd: float


class PaperJournalResponse(BaseModel):
    closed_trades: List[ClosedJournalItem]
    by_reason: List[ReasonSummaryItem]
