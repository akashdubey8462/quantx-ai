import asyncio
from contextlib import asynccontextmanager
from app.api.v1.endpoints import live
from app.services.live_feed import hub
from app.services.forward_service import forward_worker
from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from app.core.config import settings
from app.database.session import init_db
from app.api.v1.api import api_router
from app.services.market_data_service import MarketDataService
from app.services.ml_prediction_service import MLPredictionService
from app.schemas.prediction import StockInput

@asynccontextmanager
async def lifespan(app):
    init_db()
    tasks = []
    if settings.LIVE_FEEDS_ENABLED:
        tasks = [asyncio.create_task(job) for job in
                 (hub.upstream(False), hub.upstream(True), forward_worker())]
    try:
        yield
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


app = FastAPI(
    lifespan=lifespan,
    title=settings.PROJECT_NAME,
    version=settings.VERSION,
    description="Quantitative Financial Market Intelligence & Simulated Paper Trading Platform",
    docs_url="/docs",
    redoc_url="/redoc",
)

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Mount versioned API routes
app.include_router(live.router, prefix=settings.API_V1_STR + "/live", tags=["Live markets"])
app.include_router(api_router, prefix=settings.API_V1_STR)


# --- Backwards Compatibility Routes for Legacy Frontend Integrations ---
@app.get("/", tags=["System Root"])
def root():
    return {
        "status": "online",
        "service": settings.PROJECT_NAME,
        "version": settings.VERSION,
        "api_v1": settings.API_V1_STR,
        "docs_url": "/docs",
    }


@app.get("/api/symbols", tags=["Legacy Compatibility"])
def legacy_symbols():
    return MarketDataService.get_supported_assets()


@app.get("/api/candles", tags=["Legacy Compatibility"])
async def legacy_candles(
    symbol: str = Query("BTCUSDT"),
    interval: str = Query("1d"),
    range: str = Query("1y"),
):
    return await MarketDataService.get_candles(symbol=symbol, interval=interval, range_str=range)


@app.post("/predict", tags=["Legacy Compatibility"])
async def legacy_predict(payload: StockInput):
    return await MLPredictionService.predict_for_input(payload)
