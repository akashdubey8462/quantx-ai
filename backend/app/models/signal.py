from sqlalchemy import Column, String, Float, BigInteger, JSON
from app.database.base import Base, TimestampMixin


class TradingSignal(Base, TimestampMixin):
    __tablename__ = "trading_signals"

    symbol = Column(String(20), index=True, nullable=False)
    signal_type = Column(String(10), nullable=False)  # BUY, SELL, HOLD
    reference_price = Column(Float, nullable=False)
    timeframe = Column(String(10), default="1d", nullable=False)
    strategy = Column(String(50), default="Multi-Factor-Momentum", nullable=False)
    supporting_conditions = Column(JSON, nullable=True)  # Indicator values and reasons
    risk_level = Column(String(20), default="Moderate", nullable=False)  # Low, Moderate, High
    timestamp = Column(BigInteger, nullable=False)
