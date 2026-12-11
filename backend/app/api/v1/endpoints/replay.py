import secrets
from decimal import Decimal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import update
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models.replay import ReplayRound
from app.services.replay_service import cents, get_book

router = APIRouter()


class Start(BaseModel):
    origin: str | None = None


class Guess(BaseModel):
    price: Decimal = Field(gt=0, le=10_000_000, decimal_places=2)


@router.get("/scorecard")
def scorecard():
    book = get_book()
    return {
        **book.summary,
        "origins": sorted(book.forecasts),
        "origin_regimes": {d: book.regimes.get(d, "Sideways") for d in sorted(book.forecasts)},
        "model": book.model,
    }


def find_round(db, round_id):
    row = db.get(ReplayRound, round_id)
    if row is None:
        raise HTTPException(404, "Round not found")
    if row.book_version != get_book().version:
        raise HTTPException(410, "The dataset has changed. Start a new round.")
    return row


def render(row):
    return {"id": row.id, **get_book().view(row.origin, row.guess_cents)}


@router.post("/rounds", status_code=201)
def start(payload: Start, db: Session = Depends(get_db)):
    book = get_book()
    origin = payload.origin if payload.origin is not None else secrets.choice(tuple(book.forecasts))
    if origin not in book.forecasts:
        raise HTTPException(422, "Choose one of the available trading sessions.")
    row = ReplayRound(id=uuid4().hex, book_version=book.version, origin=origin)
    db.add(row)
    db.commit()
    return render(row)


@router.get("/rounds/{round_id}")
def resume(round_id: str, db: Session = Depends(get_db)):
    return render(find_round(db, round_id))


@router.post("/rounds/{round_id}/guess")
def reveal(round_id: str, payload: Guess, db: Session = Depends(get_db)):
    row = find_round(db, round_id)
    value = cents(payload.price)
    db.execute(update(ReplayRound).where(ReplayRound.id == row.id, ReplayRound.guess_cents.is_(None))
               .values(guess_cents=value))
    db.commit()
    db.refresh(row)
    if row.guess_cents != value:
        raise HTTPException(409, "A guess is already locked for this round.")
    return render(row)
