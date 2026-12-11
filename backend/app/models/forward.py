from sqlalchemy import BigInteger, Boolean, Column, Date, Float, Integer, String, UniqueConstraint

from app.database.base import Base


class ForwardForecast(Base):
    __tablename__ = "forward_forecasts"
    __table_args__ = (UniqueConstraint("symbol", "origin", name="uq_forward_symbol_origin"),)

    id = Column(Integer, primary_key=True)
    symbol = Column(String(16), nullable=False, index=True)
    origin = Column(Date, nullable=False)
    target = Column(Date, nullable=False)
    locked_at = Column(BigInteger, nullable=False)
    model = Column(String(64), nullable=False)
    source = Column(String(64), nullable=True)
    predicted = Column(Float, nullable=False)
    baseline = Column(Float, nullable=False)
    range_low = Column(Float, nullable=True)
    range_high = Column(Float, nullable=True)
    range_calibrated = Column(Boolean, nullable=True)
    calibration_samples = Column(Integer, nullable=True)
    regime = Column(String(32), nullable=True)
    actual = Column(Float)
    scored_at = Column(BigInteger)
