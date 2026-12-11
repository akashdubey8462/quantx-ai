from sqlalchemy import Column, String, Float, Integer, ForeignKey, BigInteger
from sqlalchemy.orm import relationship
from app.database.base import Base, TimestampMixin


class PaperAccount(Base, TimestampMixin):
    __tablename__ = "paper_accounts"

    user_id = Column(String(50), default="default_trader", index=True, nullable=False)
    starting_balance = Column(Float, default=100000.0, nullable=False)
    available_balance = Column(Float, default=100000.0, nullable=False)
    realized_pnl = Column(Float, default=0.0, nullable=False)
    status = Column(String(20), default="ACTIVE", nullable=False)

    positions = relationship("Position", back_populates="account", cascade="all, delete-orphan")
    orders = relationship("Order", back_populates="account", cascade="all, delete-orphan")
    trades = relationship("Trade", back_populates="account", cascade="all, delete-orphan")


class Order(Base, TimestampMixin):
    __tablename__ = "paper_orders"

    account_id = Column(Integer, ForeignKey("paper_accounts.id"), nullable=False)
    symbol = Column(String(20), index=True, nullable=False)
    side = Column(String(10), nullable=False)  # BUY or SELL
    order_type = Column(String(20), default="MARKET", nullable=False)  # MARKET, LIMIT, STOP_LOSS
    quantity = Column(Float, nullable=False)
    price = Column(Float, nullable=True)  # Limit target price
    stop_price = Column(Float, nullable=True)
    status = Column(String(20), default="PENDING", nullable=False)  # FILLED, CANCELLED, REJECTED
    filled_price = Column(Float, nullable=True)  # Execution price in USD (account currency)
    filled_quantity = Column(Float, default=0.0, nullable=False)
    fee = Column(Float, default=0.0, nullable=False)  # Fee in USD (account currency)

    # Decision journal & quote provenance fields (nullable for backwards compatibility)
    reason = Column(String(40), nullable=True)
    reason_note = Column(String(200), nullable=True)
    quote_price = Column(Float, nullable=True)
    quote_currency = Column(String(12), nullable=True)
    quote_source = Column(String(64), nullable=True)
    quote_status = Column(String(24), nullable=True)
    quote_timestamp = Column(BigInteger, nullable=True)
    forecast_price = Column(Float, nullable=True)
    forecast_range_low = Column(Float, nullable=True)
    forecast_range_high = Column(Float, nullable=True)
    forecast_signal = Column(String(12), nullable=True)
    fx_rate_to_usd = Column(Float, nullable=True)
    fx_source = Column(String(64), nullable=True)
    fx_timestamp = Column(BigInteger, nullable=True)

    account = relationship("PaperAccount", back_populates="orders")
    trades = relationship("Trade", back_populates="order")


class Position(Base, TimestampMixin):
    __tablename__ = "paper_positions"

    account_id = Column(Integer, ForeignKey("paper_accounts.id"), nullable=False)
    symbol = Column(String(20), index=True, nullable=False)
    quantity = Column(Float, default=0.0, nullable=False)
    average_entry_price = Column(Float, default=0.0, nullable=False)  # USD per unit
    current_market_price = Column(Float, default=0.0, nullable=False)  # USD per unit
    realized_pnl = Column(Float, default=0.0, nullable=False)
    total_fees_usd = Column(Float, default=0.0, nullable=True)
    asset_currency = Column(String(12), nullable=True)
    entry_reason = Column(String(40), nullable=True)

    account = relationship("PaperAccount", back_populates="positions")


class Trade(Base, TimestampMixin):
    __tablename__ = "paper_trades"

    account_id = Column(Integer, ForeignKey("paper_accounts.id"), nullable=False)
    order_id = Column(Integer, ForeignKey("paper_orders.id"), nullable=True)
    symbol = Column(String(20), index=True, nullable=False)
    side = Column(String(10), nullable=False)  # BUY or SELL
    quantity = Column(Float, nullable=False)
    execution_price = Column(Float, nullable=False)  # USD per unit
    fee = Column(Float, default=0.0, nullable=False)  # USD
    timestamp = Column(BigInteger, nullable=False)

    # Journal & realized exit attribution (nullable for older rows)
    reason = Column(String(40), nullable=True)
    reason_note = Column(String(200), nullable=True)
    quote_price = Column(Float, nullable=True)
    quote_currency = Column(String(12), nullable=True)
    fx_rate_to_usd = Column(Float, nullable=True)
    entry_price_snapshot = Column(Float, nullable=True)  # USD per unit
    entry_quote_price_snapshot = Column(Float, nullable=True)  # Native asset currency
    entry_reason_snapshot = Column(String(40), nullable=True)
    total_cycle_fees_usd = Column(Float, nullable=True)
    realized_net_pnl_usd = Column(Float, nullable=True)

    account = relationship("PaperAccount", back_populates="trades")
    order = relationship("Order", back_populates="trades")
