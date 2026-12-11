from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.schemas.backtest import (
    BacktestRequest,
    BacktestResponse,
    ChallengeSetupRequest,
    ChallengeSetupResponse,
    ChallengeRevealRequest,
    ChallengeRevealResponse,
)
from app.services.backtest_service import BacktestService

router = APIRouter()


@router.post("/run", response_model=BacktestResponse)
async def run_backtest(req: BacktestRequest):
    """Execute chronological strategy backtest accounting for fees, slippage, and drawdown."""
    try:
        return await BacktestService.run_backtest(req)
    except ValueError as val_err:
        raise HTTPException(status_code=400, detail=str(val_err))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Backtesting simulation failed: {str(e)}")


@router.post("/challenge/setup", response_model=ChallengeSetupResponse)
async def setup_unseen_challenge(req: ChallengeSetupRequest, db: Session = Depends(get_db)):
    """Evaluate candidate strategy strictly on the earlier period before locking."""
    try:
        return await BacktestService.setup_challenge(db, req)
    except ValueError as val_err:
        raise HTTPException(status_code=400, detail=str(val_err))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Challenge setup failed: {str(e)}")


@router.post("/challenge/reveal", response_model=ChallengeRevealResponse)
async def reveal_unseen_challenge(req: ChallengeRevealRequest, db: Session = Depends(get_db)):
    """Lock the strategy settings and reveal out-of-sample results on the later period."""
    try:
        return await BacktestService.reveal_challenge(db, req)
    except ValueError as val_err:
        raise HTTPException(status_code=400, detail=str(val_err))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Challenge reveal failed: {str(e)}")
