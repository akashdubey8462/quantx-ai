from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database.session import get_db
from app.services.portfolio_service import PortfolioService
from app.schemas.portfolio import PortfolioAnalyticsResponse

router = APIRouter()


@router.get("/analytics", response_model=PortfolioAnalyticsResponse)
async def get_portfolio_analytics(db: Session = Depends(get_db)):
    """Retrieve portfolio diversification, asset allocations, and win-rate statistics."""
    try:
        return await PortfolioService.get_portfolio_analytics(db)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
