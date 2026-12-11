import asyncio
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.database.session import get_db
from app.models.forward import ForwardForecast
from app.services.forward_service import bounds, latest_closed, next_date, publication_delay, publication_window
from app.services.live_feed import (
    ALL_LIVE_SYMBOLS,
    CRYPTO,
    INDIA_STOCKS,
    STOCKS,
    UTC,
    feed_descriptor,
    hub,
    minute_history,
)
from app.services.regime_service import REGIME_RULE_SUMMARY, build_scorecard_groups, interpret_forecast

router = APIRouter()


def valid(symbol: str):
    if symbol not in ALL_LIVE_SYMBOLS:
        raise HTTPException(404, "Unknown symbol")


@router.get("/{symbol}/history")
async def history(symbol: str):
    valid(symbol)
    if symbol in STOCKS and not (settings.ALPACA_API_KEY and settings.ALPACA_API_SECRET):
        raise HTTPException(503, "Alpaca credentials required for stock data")
    try:
        bars = await minute_history(symbol)
        desc = feed_descriptor(symbol)
        return {**desc, "bars": bars}
    except Exception:
        raise HTTPException(503, "Provider history is unavailable") from None


@router.get("/{symbol}/forecasts")
def forecasts(symbol: str, db: Session = Depends(get_db)):
    valid(symbol)
    all_rows = db.scalars(
        select(ForwardForecast)
        .where(ForwardForecast.symbol == symbol)
        .order_by(ForwardForecast.origin.desc())
        .limit(120)
    ).all()
    rows = all_rows[:30]

    now = datetime.now(UTC)
    origin = latest_closed(symbol, now)
    check_origin = origin
    if now >= bounds(symbol, origin)[1] + publication_window or (rows and rows[0].origin == origin):
        check_origin = next_date(symbol, origin)
    next_close = bounds(symbol, check_origin)[1]
    next_target = next_date(symbol, check_origin)

    desc = feed_descriptor(symbol, now)
    enabled = settings.LIVE_FEEDS_ENABLED and (
        symbol in CRYPTO
        or symbol in INDIA_STOCKS
        or bool(settings.ALPACA_API_KEY and settings.ALPACA_API_SECRET)
    )

    scored_records = [
        {
            "origin": r.origin.isoformat(),
            "target": r.target.isoformat(),
            "predicted": r.predicted,
            "baseline": r.baseline,
            "actual": r.actual,
            "range_low": r.range_low,
            "range_high": r.range_high,
            "regime": r.regime or "Sideways",
        }
        for r in all_rows
        if r.actual is not None
    ]
    groups = build_scorecard_groups(
        scored_records,
        currency_symbol=desc["currency_symbol"],
        coverage_window=30,
    )
    all_group = groups["All"]

    def serialize_row(r: ForwardForecast) -> dict:
        in_range = None
        if r.actual is not None and r.range_low is not None and r.range_high is not None:
            in_range = r.range_low - 1e-9 <= r.actual <= r.range_high + 1e-9
        interp = interpret_forecast(
            r.baseline,
            r.predicted,
            r.range_low if r.range_calibrated else None,
            r.range_high if r.range_calibrated else None,
            desc["currency_symbol"],
        )
        return dict(
            origin=r.origin,
            target=r.target,
            locked_at=r.locked_at,
            model=r.model,
            source=r.source or desc["source"],
            predicted=r.predicted,
            baseline=r.baseline,
            range_low=r.range_low,
            range_high=r.range_high,
            range_calibrated=r.range_calibrated,
            calibration_samples=r.calibration_samples,
            regime=r.regime,
            interpretation=interp["text"],
            actual=r.actual,
            scored_at=r.scored_at,
            in_range=in_range,
            model_error=None if r.actual is None else round(abs(r.actual - r.predicted), 4),
            baseline_error=None if r.actual is None else round(abs(r.actual - r.baseline), 4),
        )

    next_eligible_ts = int((next_close + publication_delay).timestamp()) if enabled else None
    if rows:
        empty_reason = None
    elif symbol in STOCKS and not (settings.ALPACA_API_KEY and settings.ALPACA_API_SECRET):
        empty_reason = "Recording unavailable for US stocks until ALPACA_API_KEY and ALPACA_API_SECRET are configured in backend/.env."
    elif not settings.LIVE_FEEDS_ENABLED:
        empty_reason = "Daily background forecast recording is disabled (LIVE_FEEDS_ENABLED=false)."
    else:
        empty_reason = f"No live forecast recorded in advance yet. Next eligible recording is after {next_target.isoformat()} session setup."

    return {
        **desc,
        "next_check": next_eligible_ts,
        "next_eligible_session": next_target.isoformat() if enabled else None,
        "empty_reason": empty_reason,
        "coverage": {
            "hits": all_group["coverage_hits"],
            "total": all_group["coverage_total"],
            "pct": all_group["coverage_pct"],
            "text": all_group["coverage_text"],
        },
        "scorecard": {
            "groups": groups,
            "regime_rule": REGIME_RULE_SUMMARY,
        },
        "rows": [serialize_row(r) for r in rows],
    }


@router.websocket("/{symbol}/stream")
async def stream(ws: WebSocket, symbol: str):
    origin = ws.headers.get("origin")
    if symbol not in ALL_LIVE_SYMBOLS or (origin and origin not in settings.CORS_ORIGINS):
        await ws.close(code=1008)
        return
    await ws.accept()
    if symbol in INDIA_STOCKS:
        desc = feed_descriptor(symbol)
        state = desc["feed_mode"]
        msg = (
            "Delayed NSE snapshot (Yahoo Finance · 09:15–15:30 IST)"
            if state == "delayed"
            else "Historical NSE session (market closed · Yahoo Finance)"
        )
        await ws.send_json({"type": "status", "state": state, "message": msg})
        try:
            while True:
                msg = await ws.receive()
                if msg["type"] == "websocket.disconnect":
                    break
        except (WebSocketDisconnect, OSError):
            pass
        return

    queue = asyncio.Queue(maxsize=160)
    hub.listeners[symbol].add(queue)
    initial = hub.status.get(symbol, dict(type="status", state="connecting", message="Connecting to feed"))
    try:
        await ws.send_json(initial)
        for kind in ("bar", "price"):
            if event := hub.latest.get((symbol, kind)):
                await ws.send_json(event)

        async def send_updates():
            while True:
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=12)
                except asyncio.TimeoutError:
                    event = {"type": "heartbeat"}
                await ws.send_json(event)

        async def wait_for_disconnect():
            while (await ws.receive())["type"] != "websocket.disconnect":
                pass

        tasks = [asyncio.create_task(send_updates()), asyncio.create_task(wait_for_disconnect())]
        try:
            done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            for task in done:
                task.result()
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
    except (WebSocketDisconnect, OSError):
        pass
    finally:
        hub.listeners[symbol].discard(queue)
