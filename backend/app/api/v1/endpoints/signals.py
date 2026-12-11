from fastapi import APIRouter, Query, HTTPException
from app.services.signal_service import SignalService
from app.schemas.signal import SignalResponse

router = APIRouter()


@router.get("/signals", response_model=SignalResponse)
async def get_trading_signal(
    symbol: str = Query("BTCUSDT", description="Target market symbol"),
):
    """Generate multi-factor BUY / SELL / HOLD signal with quantitative rationale."""
    try:
        return await SignalService.generate_signal(symbol=symbol)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Trading signal generation failed: {str(e)}")
