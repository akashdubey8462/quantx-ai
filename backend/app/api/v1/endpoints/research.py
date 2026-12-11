from typing import Dict, Any
from fastapi import APIRouter, Query, HTTPException
from app.services.research_service import ResearchAssistantService

router = APIRouter()


@router.get("/brief/{symbol}")
async def get_market_brief(symbol: str):
    """Retrieve an AI-generated factual market intelligence briefing."""
    try:
        return await ResearchAssistantService.generate_market_brief(symbol)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
