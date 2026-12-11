from fastapi import APIRouter, HTTPException
from app.schemas.prediction import StockInput, PredictionResponse
from app.services.ml_prediction_service import MLPredictionService

router = APIRouter()


@router.post("/predict", response_model=PredictionResponse)
async def predict_price(payload: StockInput):
    """Run machine learning inference & multi-factor scenario forecasting."""
    try:
        return await MLPredictionService.predict_for_input(payload)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"ML Prediction calculation error: {str(e)}")
