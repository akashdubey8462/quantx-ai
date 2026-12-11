from fastapi import APIRouter
from app.api.v1.endpoints import (
    health,
    market_data,
    predictions,
    technical,
    signals,
    paper_trading,
    backtesting,
    portfolio,
    alerts,
    research,
    replay,
)

api_router = APIRouter()

api_router.include_router(health.router, prefix="/health", tags=["System Health"])
api_router.include_router(market_data.router, prefix="/market", tags=["Market Data"])
api_router.include_router(predictions.router, prefix="/predictions", tags=["ML Predictions"])
api_router.include_router(technical.router, prefix="/technical", tags=["Technical Analysis"])
api_router.include_router(signals.router, prefix="/signals", tags=["Trading Signals"])
api_router.include_router(paper_trading.router, prefix="/paper", tags=["Paper Trading"])
api_router.include_router(backtesting.router, prefix="/backtest", tags=["Strategy Backtesting"])
api_router.include_router(portfolio.router, prefix="/portfolio", tags=["Portfolio Analytics"])
api_router.include_router(alerts.router, prefix="/alerts", tags=["Price Alerts"])
api_router.include_router(research.router, prefix="/research", tags=["AI Market Research"])
api_router.include_router(replay.router, prefix="/replay", tags=["Forecast Replay"])
