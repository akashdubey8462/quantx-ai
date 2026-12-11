from fastapi import APIRouter, Query, HTTPException
from app.services.market_data_service import MarketDataService
from app.services.technical_analysis_service import TechnicalAnalysisService
from app.schemas.technical import IndicatorResponse

router = APIRouter()


@router.get("/indicators", response_model=IndicatorResponse)
async def get_indicators(
    symbol: str = Query("BTCUSDT", description="Market asset symbol"),
    interval: str = Query("1d", description="Interval: 15m, 1h, 4h, 1d, 1w"),
    range: str = Query("1y", description="Data range: 1mo, 3mo, 6mo, 1y, 5y"),
):
    """Calculate institutional-grade quantitative indicators: SMA, EMA, RSI, MACD, Bollinger Bands, ATR."""
    try:
        candles_res = await MarketDataService.get_candles(symbol=symbol, interval=interval, range_str=range)
        indicators = TechnicalAnalysisService.calculate_indicators(candles_res.candles)
        return IndicatorResponse(
            symbol=symbol,
            interval=interval,
            count=len(candles_res.candles),
            indicators=indicators,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Technical indicator error: {str(e)}")
