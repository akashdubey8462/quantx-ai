from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field


class BacktestRequest(BaseModel):
    symbol: str = "BTCUSDT"
    strategy: str = Field(default="SMA_CROSSOVER", description="SMA_CROSSOVER, RSI_MOMENTUM, MACD_TREND")
    interval: str = "1d"
    range: str = "1y"
    initial_capital: float = Field(default=100000.0, gt=0)
    parameters: Optional[Dict[str, Any]] = None


class BacktestTradeItem(BaseModel):
    entry_time: int
    exit_time: int
    side: str
    entry_price: float
    exit_price: float
    quantity: float
    gross_pnl: float
    entry_fee: float
    exit_fee: float
    fee: float
    slippage_cost: float
    pnl: float
    pnl_pct: float
    forced_close: bool = False


class BacktestEquityPoint(BaseModel):
    time: int
    equity: float
    benchmark_equity: float


class BacktestResponse(BaseModel):
    strategy_name: str
    symbol: str
    currency: str = "USD"
    currency_symbol: str = "$"
    interval: str
    requested_interval: str = "1d"
    interval_note: Optional[str] = None
    start_date: str
    end_date: str
    candles_count: int
    initial_capital: float
    final_capital: float
    total_net_trade_pnl: float
    total_entry_fees: float
    total_exit_fees: float
    total_fees: float
    total_slippage_cost: float
    open_position_value: float = 0.0
    total_return_pct: float
    benchmark_return_pct: float
    benchmark_max_drawdown_pct: float
    sharpe_ratio: float
    max_drawdown_pct: float
    win_rate_pct: float
    total_trades: int
    profitable_trades: int
    losing_trades: int
    profit_factor: float
    rsi_thresholds: Optional[Dict[str, float]] = None
    equity_curve: List[BacktestEquityPoint]
    trades: List[BacktestTradeItem]


class ChallengeSetupRequest(BaseModel):
    symbol: str = "BTCUSDT"
    strategy: str = "SMA_CROSSOVER"
    range: str = "1y"
    initial_capital: float = Field(default=100000.0, gt=0)
    parameters: Optional[Dict[str, Any]] = None


class ChallengeSetupResponse(BaseModel):
    challenge_id: str
    symbol: str
    strategy_name: str
    range: str
    earlier_start: str
    earlier_end: str
    earlier_candles_count: int
    unseen_candles_count: int
    is_practice: bool
    earlier_result: BacktestResponse


class ChallengeRevealRequest(BaseModel):
    challenge_id: str


class ChallengeRevealResponse(BaseModel):
    challenge_id: str
    symbol: str
    strategy_name: str
    locked: bool
    is_practice: bool
    unseen_start: str
    unseen_end: str
    earlier_result: BacktestResponse
    unseen_result: BacktestResponse
