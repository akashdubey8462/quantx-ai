from typing import List
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database.session import get_db
from app.services.market_data_service import MarketDataService
from app.services.ml_prediction_service import MLPredictionService
from app.services.paper_trading_service import PaperTradingService
from app.services.regime_service import interpret_forecast
from app.schemas.paper_trading import (
    OrderCreate,
    OrderResponse,
    PositionResponse,
    AccountSummaryResponse,
    PaperJournalResponse,
)

router = APIRouter()


@router.get("/account", response_model=AccountSummaryResponse)
async def get_account(db: Session = Depends(get_db)):
    """Retrieve virtual paper trading account summary, total portfolio value, and P&L."""
    try:
        return await PaperTradingService.get_account_summary(db)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/orders", response_model=OrderResponse)
async def create_order(order_in: OrderCreate, db: Session = Depends(get_db)):
    """Simulate order execution with balance verification, fees, FX conversion, and decision journal."""
    try:
        return await PaperTradingService.place_order(db, order_in)
    except ValueError as val_err:
        raise HTTPException(status_code=400, detail=str(val_err))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Order execution failure: {str(e)}")


@router.get("/orders", response_model=List[OrderResponse])
def get_orders(db: Session = Depends(get_db)):
    """List historical simulated orders."""
    return PaperTradingService.get_orders(db)


@router.get("/positions", response_model=List[PositionResponse])
async def get_positions(db: Session = Depends(get_db)):
    """List active virtual holdings with real-time mark-to-market valuations."""
    try:
        return await PaperTradingService.get_positions(db)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/journal", response_model=PaperJournalResponse)
def get_journal(db: Session = Depends(get_db)):
    """Return closed trade decision journal and performance grouped by reason."""
    return PaperTradingService.get_journal(db)


@router.get("/quote/{symbol}")
async def get_order_quote(symbol: str):
    """Return native-currency quote provenance, optional USD/INR FX rate, and current forecast snapshot."""
    sym = symbol.upper()
    meta = MarketDataService.get_asset_meta(sym)
    candles_res = await MarketDataService.get_candles(symbol=sym, interval="1d", range_str="1y")
    if not candles_res.candles:
        raise HTTPException(status_code=404, detail=f"No quote available for {sym}")
    latest = candles_res.candles[-1]
    fx = None
    fx_error = None
    if meta["currency"] == "INR":
        try:
            fx = await MarketDataService.get_usd_inr_rate()
        except ValueError as exc:
            fx_error = str(exc)

    ml_res = MLPredictionService.train_and_predict(candles_res.candles)
    forecast = None
    if "error" not in ml_res and ml_res.get("predicted_price") is not None:
        r_low = ml_res.get("range_low") if ml_res.get("range_calibrated") else None
        r_high = ml_res.get("range_high") if ml_res.get("range_calibrated") else None
        interp = interpret_forecast(latest.close, ml_res["predicted_price"], r_low, r_high, meta["currency_symbol"])
        forecast = {
            "predicted_price": ml_res["predicted_price"],
            "expected_change_percent": ml_res["expected_change_percent"],
            "range_low": r_low,
            "range_high": r_high,
            "range_calibrated": ml_res.get("range_calibrated", False),
            "interpretation": interp["text"],
        }

    return {
        "symbol": sym,
        "currency": meta["currency"],
        "currency_symbol": meta["currency_symbol"],
        "timezone": meta["timezone"],
        "price": latest.close,
        "source": candles_res.source,
        "quote_status": candles_res.quote_status,
        "market_timestamp": candles_res.market_timestamp or latest.time,
        "fx": fx,
        "fx_error": fx_error,
        "forecast": forecast,
    }


@router.post("/reset", response_model=AccountSummaryResponse)
def reset_account(db: Session = Depends(get_db)):
    """Reset virtual account back to initial $100,000 USD balance."""
    return PaperTradingService.reset_account(db)
