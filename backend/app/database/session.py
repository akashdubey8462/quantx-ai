from typing import Dict, Generator
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker, Session
from app.core.config import settings
from app.database.base import Base

# Configure engine with thread checks disabled for SQLite development compatibility
is_sqlite = settings.DATABASE_URL.startswith("sqlite")
connect_args = {"check_same_thread": False} if is_sqlite else {}

engine = create_engine(
    settings.DATABASE_URL,
    connect_args=connect_args,
    echo=False,
    future=True
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def _add_missing_columns(table_name: str, additions: Dict[str, str]) -> None:
    inspector = inspect(engine)
    if table_name not in inspector.get_table_names():
        return
    existing = {col["name"] for col in inspector.get_columns(table_name)}
    missing = [(name, col_type) for name, col_type in additions.items() if name not in existing]
    if not missing:
        return
    with engine.begin() as conn:
        for name, col_type in missing:
            conn.execute(text(f"ALTER TABLE {table_name} ADD COLUMN {name} {col_type}"))


def _migrate_existing_tables() -> None:
    """Safely add new nullable columns to existing SQLite databases without losing user rows."""
    _add_missing_columns("forward_forecasts", {
        "source": "VARCHAR(64)",
        "range_low": "FLOAT",
        "range_high": "FLOAT",
        "range_calibrated": "BOOLEAN",
        "calibration_samples": "INTEGER",
        "regime": "VARCHAR(32)",
    })
    _add_missing_columns("paper_orders", {
        "reason": "VARCHAR(40)",
        "reason_note": "VARCHAR(200)",
        "quote_price": "FLOAT",
        "quote_currency": "VARCHAR(12)",
        "quote_source": "VARCHAR(64)",
        "quote_status": "VARCHAR(24)",
        "quote_timestamp": "BIGINT",
        "forecast_price": "FLOAT",
        "forecast_range_low": "FLOAT",
        "forecast_range_high": "FLOAT",
        "forecast_signal": "VARCHAR(12)",
        "fx_rate_to_usd": "FLOAT",
        "fx_source": "VARCHAR(64)",
        "fx_timestamp": "BIGINT",
    })
    _add_missing_columns("paper_positions", {
        "total_fees_usd": "FLOAT DEFAULT 0.0",
        "asset_currency": "VARCHAR(12)",
        "entry_reason": "VARCHAR(40)",
    })
    _add_missing_columns("paper_trades", {
        "reason": "VARCHAR(40)",
        "reason_note": "VARCHAR(200)",
        "quote_price": "FLOAT",
        "quote_currency": "VARCHAR(12)",
        "fx_rate_to_usd": "FLOAT",
        "entry_price_snapshot": "FLOAT",
        "entry_quote_price_snapshot": "FLOAT",
        "entry_reason_snapshot": "VARCHAR(40)",
        "total_cycle_fees_usd": "FLOAT",
        "realized_net_pnl_usd": "FLOAT",
    })


def get_db() -> Generator[Session, None, None]:
    """FastAPI Dependency for database session lifecycle management."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    """Create all registered database tables and apply additive column migrations."""
    import app.models  # noqa: F401
    Base.metadata.create_all(bind=engine)
    _migrate_existing_tables()
