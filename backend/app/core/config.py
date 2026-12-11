import os
import json
from typing import List, Optional, Any, Union
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field, SecretStr, field_validator


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        case_sensitive=True,
        env_file=".env",
        extra="allow"
    )

    PROJECT_NAME: str = "QUANTX AI"
    VERSION: str = "2.0.0"
    API_V1_STR: str = "/api/v1"
    
    # Database configuration (PostgreSQL supported, SQLite fallback for seamless local execution)
    DATABASE_URL: str = Field(
        default_factory=lambda: os.getenv("DATABASE_URL", "sqlite:///./quantx.db")
    )
    
    # CORS Configuration
    CORS_ORIGINS: List[str] = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:8000",
        "http://127.0.0.1:8000",
    ]

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def assemble_cors_origins(cls, v: Any) -> List[str]:
        if isinstance(v, str):
            v_str = v.strip()
            if v_str.startswith("[") and v_str.endswith("]"):
                try:
                    return json.loads(v_str)
                except Exception:
                    pass
            return [item.strip() for item in v_str.split(",") if item.strip()]
        elif isinstance(v, list):
            return v
        return []
    
    # Market Data API Endpoints
    BINANCE_REST_URL: str = "https://api.binance.com/api/v3"
    BINANCE_WS_URL: str = "wss://stream.binance.com:9443/ws"
    YAHOO_CHART_URL: str = "https://query1.finance.yahoo.com/v8/finance/chart"
    
    LIVE_FEEDS_ENABLED: bool = True
    LIVE_BINANCE_REST: str = "https://data-api.binance.vision/api/v3"
    LIVE_BINANCE_WS: str = "wss://data-stream.binance.vision/ws"
    ALPACA_API_KEY: Optional[SecretStr] = None
    ALPACA_API_SECRET: Optional[SecretStr] = None

    # In-memory cache TTL in seconds
    CANDLE_CACHE_TTL: int = 15
    
    # Virtual Paper Trading Configuration
    INITIAL_PAPER_BALANCE: float = 100000.0  # $100,000 USD virtual starting balance
    SIMULATED_COMMISSION_RATE: float = 0.001  # 0.1% transaction fee
    SIMULATED_SLIPPAGE_RATE: float = 0.0005   # 0.05% slippage
    
    # Optional LLM Integration for Research Assistant
    OPENAI_API_KEY: Optional[str] = None
    ANTHROPIC_API_KEY: Optional[str] = None
    
    # Application Security
    SECRET_KEY: str = "quantx-super-secret-dev-key-change-in-production"


settings = Settings()
