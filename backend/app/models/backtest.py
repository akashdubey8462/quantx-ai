from sqlalchemy import BigInteger, Boolean, Column, String, Float, Integer, JSON
from app.database.base import Base, TimestampMixin


class BacktestRun(Base, TimestampMixin):
    __tablename__ = "backtest_runs"

    strategy_name = Column(String(50), nullable=False)
    symbol = Column(String(20), index=True, nullable=False)
    interval = Column(String(10), default="1d", nullable=False)
    initial_capital = Column(Float, default=100000.0, nullable=False)
    final_capital = Column(Float, nullable=False)
    total_return_pct = Column(Float, nullable=False)
    sharpe_ratio = Column(Float, nullable=True)
    max_drawdown_pct = Column(Float, nullable=True)
    win_rate_pct = Column(Float, nullable=True)
    trades_count = Column(Integer, default=0, nullable=False)
    equity_curve_json = Column(JSON, nullable=True)
    trades_json = Column(JSON, nullable=True)


class BacktestChallenge(Base, TimestampMixin):
    __tablename__ = "backtest_challenges"

    challenge_id = Column(String(36), unique=True, index=True, nullable=False)
    symbol = Column(String(20), index=True, nullable=False)
    range_str = Column(String(16), nullable=False)
    interval = Column(String(10), default="1d", nullable=False)
    initial_capital = Column(Float, default=100000.0, nullable=False)
    strategy_name = Column(String(50), nullable=False)
    parameters_json = Column(JSON, nullable=True)
    split_time = Column(BigInteger, nullable=False)
    is_locked = Column(Boolean, default=False, nullable=False)
    is_revealed = Column(Boolean, default=False, nullable=False)
    is_practice = Column(Boolean, default=False, nullable=False)
