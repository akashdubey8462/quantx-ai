from typing import List, Optional
from fastapi import APIRouter, Depends, Query, HTTPException
from sqlalchemy.orm import Session
from app.database.session import get_db
from app.services.alert_service import AlertService
from app.schemas.alert import AlertCreate, AlertResponse

router = APIRouter()


@router.post("/", response_model=AlertResponse)
def create_alert(alert_in: AlertCreate, db: Session = Depends(get_db)):
    """Create a new price or percentage change target alert."""
    try:
        return AlertService.create_alert(db, alert_in)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/", response_model=List[AlertResponse])
def get_alerts(symbol: Optional[str] = Query(None), db: Session = Depends(get_db)):
    """Retrieve all price alerts."""
    return AlertService.get_alerts(db, symbol)


@router.post("/evaluate/{symbol}", response_model=List[AlertResponse])
async def evaluate_alerts(symbol: str, db: Session = Depends(get_db)):
    """Evaluate and trigger active alerts against current market price."""
    try:
        return await AlertService.evaluate_alerts(db, symbol)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
