from sqlalchemy import Column, String, Float, BigInteger, Index
from app.database.base import Base, TimestampMixin


class HistoricalCandle(Base, TimestampMixin):
    __tablename__ = "historical_candles"

    symbol = Column(String(20), index=True, nullable=False)
    timestamp = Column(BigInteger, index=True, nullable=False)  # Unix epoch in seconds
    open = Column(Float, nullable=False)
    high = Column(Float, nullable=False)
    low = Column(Float, nullable=False)
    close = Column(Float, nullable=False)
    volume = Column(Float, nullable=False, default=0.0)
    interval = Column(String(10), default="1d", nullable=False)
    source = Column(String(30), default="binance", nullable=False)

    __table_args__ = (
        Index("idx_symbol_interval_time", "symbol", "interval", "timestamp", unique=True),
    )
