from typing import List, Optional
from fastapi import APIRouter, Query, HTTPException
from app.services.market_data_service import MarketDataService
from app.schemas.market_data import CandlesResponse, AssetResponse

router = APIRouter()


@router.get("/symbols", response_model=List[AssetResponse])
def get_symbols():
    """Retrieve all supported market assets."""
    return MarketDataService.get_supported_assets()


@router.get("/candles", response_model=CandlesResponse)
async def get_candles(
    symbol: str = Query("BTCUSDT", description="Market asset symbol, e.g. BTCUSDT, AAPL"),
    interval: str = Query("1d", description="Timeframe interval: 1m, 5m, 15m, 1h, 4h, 1d, 1w"),
    range: str = Query("1y", description="Historical range: 1mo, 3mo, 6mo, 1y, 5y, all"),
):
    """Fetch multi-timeframe normalized candlestick series with technical summaries."""
    try:
        return await MarketDataService.get_candles(symbol=symbol, interval=interval, range_str=range)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Market data retrieval failure: {str(e)}")
