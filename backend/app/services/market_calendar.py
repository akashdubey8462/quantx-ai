"""Shared exchange calendars, timezones, and symbol market-group helpers."""
from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from functools import lru_cache
from zoneinfo import ZoneInfo

import exchange_calendars as xc

from app.services.market_data_service import SUPPORTED_ASSETS

UTC = timezone.utc
NY = ZoneInfo("America/New_York")
IST = ZoneInfo("Asia/Kolkata")

CRYPTO = tuple(a["symbol"] for a in SUPPORTED_ASSETS if a["category"] == "Crypto")
STOCKS = tuple(a["symbol"] for a in SUPPORTED_ASSETS if a["category"] == "Stock")
INDIA_STOCKS = tuple(a["symbol"] for a in SUPPORTED_ASSETS if a["category"] == "Indian Stock")


@lru_cache(maxsize=2)
def get_calendar(name: str):
    return xc.get_calendar(name)


def exchange_for(symbol: str):
    if symbol in INDIA_STOCKS or symbol.endswith(".NS") or symbol.endswith(".BO"):
        return get_calendar("XBOM")
    if symbol in CRYPTO:
        return None
    return get_calendar("XNYS")


def tz_for(symbol: str):
    if symbol in INDIA_STOCKS or symbol.endswith(".NS") or symbol.endswith(".BO"):
        return IST
    if symbol in CRYPTO:
        return UTC
    return NY


def bounds(symbol: str, session: date):
    if symbol in CRYPTO:
        opened = datetime.combine(session, time.min, UTC)
        return opened, opened + timedelta(days=1)
    cal = exchange_for(symbol)
    return cal.session_open(session).to_pydatetime(), cal.session_close(session).to_pydatetime()


def next_date(symbol: str, session: date) -> date:
    if symbol in CRYPTO:
        return session + timedelta(days=1)
    cal = exchange_for(symbol)
    # If session is not itself a trading day (e.g., holiday/weekend), find next valid session.
    resolved = cal.date_to_session(session, direction="previous")
    return cal.next_session(resolved).date()


def latest_closed(symbol: str, now: datetime) -> date:
    if symbol in CRYPTO:
        return now.astimezone(UTC).date() - timedelta(days=1)
    cal = exchange_for(symbol)
    tz = tz_for(symbol)
    session = cal.date_to_session(now.astimezone(tz).date(), direction="previous")
    if cal.session_close(session) > now:
        session = cal.previous_session(session)
    return session.date()


def is_session_open(symbol: str, now: datetime | None = None) -> bool:
    if symbol in CRYPTO:
        return True
    now = now or datetime.now(UTC)
    cal = exchange_for(symbol)
    tz = tz_for(symbol)
    local_date = now.astimezone(tz).date()
    if not cal.is_session(local_date):
        return False
    opened, closed = bounds(symbol, local_date)
    return opened <= now <= closed


def next_session_for_timestamp(symbol: str, timestamp: int) -> str:
    tz = tz_for(symbol)
    origin_date = datetime.fromtimestamp(timestamp, tz).date()
    return next_date(symbol, origin_date).isoformat()
