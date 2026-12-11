from sqlalchemy import Column, String, Float, Boolean, BigInteger
from app.database.base import Base, TimestampMixin


class PriceAlert(Base, TimestampMixin):
    __tablename__ = "price_alerts"

    symbol = Column(String(20), index=True, nullable=False)
    alert_type = Column(String(20), default="PRICE_TARGET", nullable=False)  # PRICE_TARGET, PCT_CHANGE
    target_value = Column(Float, nullable=False)
    condition = Column(String(10), default="ABOVE", nullable=False)  # ABOVE, BELOW
    is_active = Column(Boolean, default=True, nullable=False)
    is_triggered = Column(Boolean, default=False, nullable=False)
    triggered_at = Column(BigInteger, nullable=True)
    note = Column(String(255), nullable=True)
