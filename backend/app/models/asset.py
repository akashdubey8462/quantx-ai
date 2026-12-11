from sqlalchemy import Column, String, Boolean
from app.database.base import Base, TimestampMixin


class Asset(Base, TimestampMixin):
    __tablename__ = "assets"

    symbol = Column(String(20), unique=True, index=True, nullable=False)
    name = Column(String(100), nullable=False)
    category = Column(String(20), nullable=False)  # "Crypto" or "Stock"
    icon = Column(String(10), nullable=True)
    pair = Column(String(30), nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
