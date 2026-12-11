from typing import List, Optional
from pydantic import BaseModel


class AllocationItem(BaseModel):
    symbol: str
    value: float
    percentage: float


class PortfolioAnalyticsResponse(BaseModel):
    account_currency: str = "USD"
    total_portfolio_value: float
    cash_balance: float
    invested_capital: float
    total_profit_loss: float
    total_return_pct: float
    allocations: List[AllocationItem]
    win_rate: Optional[float] = None
    closed_trades_count: int = 0
    open_positions_count: int = 0
    total_trades_count: int
    winning_trades_count: int
    losing_trades_count: int
