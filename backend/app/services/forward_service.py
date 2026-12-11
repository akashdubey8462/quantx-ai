"""Seal forecasts shortly after a completed session; settle only the exact target."""
import asyncio
import logging
from datetime import datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError

from app.core.config import settings
from app.database.session import SessionLocal
from app.models.forward import ForwardForecast
from app.schemas.market_data import CandleItem
from app.services.live_feed import binance_bars, source as feed_source_name, stock_bars, yahoo_bars
from app.services.market_calendar import (
    CRYPTO,
    INDIA_STOCKS,
    IST,
    NY,
    STOCKS,
    UTC,
    bounds,
    exchange_for,
    get_calendar,
    latest_closed,
    next_date,
)
from app.services.ml_prediction_service import MLPredictionService
from app.services.regime_service import classify_market_regime

log = logging.getLogger(__name__)
publication_delay = timedelta(minutes=1)
publication_window = timedelta(minutes=10)


def exchange():
    return get_calendar("XNYS")


def eligible(symbol, origin, now):
    close = bounds(symbol, origin)[1]
    return close + publication_delay <= now < close + publication_window


def aggregate_sessions(bars):
    # Intraday data also contains extended-hours trades. Keep regular-session
    # bars only, including the shorter trading window on early-close dates.
    grouped = {}
    for b in bars:
        session = datetime.fromtimestamp(b["time"], NY).date()
        grouped.setdefault(session, {})[b["time"]] = b
    result = {}
    cal = exchange()
    for session, values in sorted(grouped.items()):
        if not cal.is_session(session):
            continue
        start, end = (int(t.timestamp()) for t in bounds("AAPL", session))
        if start not in values or end - 900 not in values:
            continue
        regular = [values[t] for t in sorted(values) if start <= t < end]
        result[session] = CandleItem(time=start, open=regular[0]["open"],
                                     high=max(b["high"] for b in regular), low=min(b["low"] for b in regular),
                                     close=regular[-1]["close"], volume=sum(b["volume"] for b in regular))
    return result


async def daily_history(symbol, through, training):
    end = bounds(symbol, through)[1]
    if symbol in CRYPTO:
        bars = await binance_bars(symbol, "1d", 180 if training else 1, end=end)
        return {datetime.fromtimestamp(b["time"], UTC).date(): CandleItem(**b)
                for b in bars if b["time"] + 86400 <= end.timestamp()}
    if symbol in INDIA_STOCKS or symbol.endswith(".NS") or symbol.endswith(".BO"):
        cal = exchange_for(symbol)
        bars = await yahoo_bars(symbol, "1d", "1y" if training else "1mo")
        result = {}
        for b in bars:
            session = datetime.fromtimestamp(b["time"], IST).date()
            if cal.is_session(session) and bounds(symbol, session)[1] <= end:
                result[session] = CandleItem(**b)
        return result
    start = end - timedelta(days=230 if training else 1)
    return aggregate_sessions(await stock_bars(symbol, "15Min", start, end))


def due_work(symbol, origin, now):
    with SessionLocal() as db:
        ready = db.scalars(select(ForwardForecast.target).where(
            ForwardForecast.symbol == symbol, ForwardForecast.actual.is_(None),
            ForwardForecast.target <= origin)).all()
        sealed = db.scalar(select(ForwardForecast.id).where(
            ForwardForecast.symbol == symbol, ForwardForecast.origin == origin))
    return ready, sealed is None and eligible(symbol, origin, now)


def settle(symbol, target, price, observed):
    if observed < bounds(symbol, target)[1] + publication_delay:
        return
    with SessionLocal.begin() as db:
        db.execute(update(ForwardForecast).where(ForwardForecast.symbol == symbol,
                   ForwardForecast.target == target, ForwardForecast.actual.is_(None))
                   .values(actual=price, scored_at=int(observed.timestamp())))


def seal(symbol, origin, candles, clock):
    if origin not in candles:
        return
    history = [candles[d] for d in sorted(candles) if d <= origin]
    result = MLPredictionService.train_and_predict(history)
    if "error" in result:
        return
    regime_info = classify_market_regime(history)
    target = next_date(symbol, origin)
    now = clock()  # Measure publication time after fitting.
    if not eligible(symbol, origin, now) or now >= bounds(symbol, target)[1]:
        return
    record = ForwardForecast(
        symbol=symbol,
        origin=origin,
        target=target,
        locked_at=int(now.timestamp()),
        model=MLPredictionService.MODEL_VERSION,
        source=feed_source_name(symbol),
        predicted=result["predicted_price"],
        baseline=candles[origin].close,
        range_low=result.get("range_low"),
        range_high=result.get("range_high"),
        range_calibrated=result.get("range_calibrated"),
        calibration_samples=result.get("calibration_samples"),
        regime=result.get("regime") or regime_info["regime"],
    )
    try:
        with SessionLocal.begin() as db:
            db.add(record)
    except IntegrityError:
        # A concurrent worker can seal the same session first. Verify that row.
        with SessionLocal() as db:
            if db.scalar(select(ForwardForecast.id).where(ForwardForecast.symbol == symbol,
                                                          ForwardForecast.origin == origin)) is None:
                raise


async def reconcile(symbol, clock=lambda: datetime.now(UTC)):
    now = clock()
    origin = latest_closed(symbol, now)
    due, create = due_work(symbol, origin, now)
    if not due and not create:
        return
    candles = {}
    if create:
        candles = await daily_history(symbol, origin, training=True)
        await asyncio.to_thread(seal, symbol, origin, candles, clock)
    for target in due:
        if target not in candles:
            candles.update(await daily_history(symbol, target, training=False))
        if target in candles:
            settle(symbol, target, candles[target].close, clock())


async def forward_worker():
    symbols = CRYPTO + (STOCKS if settings.ALPACA_API_KEY and settings.ALPACA_API_SECRET else ()) + INDIA_STOCKS
    while True:
        results = await asyncio.gather(*(reconcile(s) for s in symbols), return_exceptions=True)
        for symbol, result in zip(symbols, results):
            if isinstance(result, Exception):
                log.warning("Daily forecast check for %s failed (%s); will retry", symbol, type(result).__name__)
        await asyncio.sleep(45)
