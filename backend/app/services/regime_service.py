"""Shared market-condition classification, coverage formatting, and scorecard aggregation."""
from __future__ import annotations

from typing import Any, Dict, Iterable, List, Optional, Sequence
import numpy as np

from app.schemas.market_data import CandleItem

REGIME_GROUPS = ("All", "Trending", "Sideways", "High Volatility")
CALIBRATION_MIN_SAMPLES = 5

REGIME_RULE_SUMMARY = (
    "Classified using only candles available through the forecast origin: "
    "(1) High Volatility if 10-session return volatility exceeds 1.25x its trailing 60-session baseline "
    "(checked first); (2) Trending if the close is at least 2.0% away from its 20-session SMA; "
    "(3) Sideways otherwise."
)

RANGE_80_EXPLANATION = (
    "Estimated from the 80th percentile of past out-of-sample absolute return errors available before the forecast date. "
    "Observed range coverage (how often actual closes fell inside this band) is tracked separately from directional hit rate."
)

FORECAST_INTERPRETATION_RULE = (
    "Compares |predicted_close - current_close| against the 80% range half-width: "
    "<15% = small move relative to typical error; 15%–50% = moderate move; >=50% = notable move."
)


def _format_currency_move(amount: float, currency_symbol: str) -> str:
    abs_amt = abs(amount)
    if currency_symbol == "₹" and abs_amt < 1.0:
        paise = round(abs_amt * 100)
        return f"{paise} paise ({currency_symbol}{abs_amt:.2f})"
    return f"{currency_symbol}{abs_amt:,.2f}"


def interpret_forecast(
    current_price: float,
    predicted_price: float,
    range_low: Optional[float],
    range_high: Optional[float],
    currency_symbol: str = "$",
) -> Dict[str, Any]:
    """Explain in plain language whether a predicted move is meaningful vs the 80% range."""
    move_abs = round(predicted_price - current_price, 2)
    move_pct = ((predicted_price - current_price) / current_price * 100.0) if current_price > 0 else 0.0
    sign = "+" if move_abs >= 0 else "-"
    move_label = _format_currency_move(move_abs, currency_symbol)

    if range_low is None or range_high is None:
        return {
            "move_amount": move_abs,
            "move_pct": round(move_pct, 2),
            "strength": "calibrating",
            "text": (
                f"Expected move is {sign}{currency_symbol}{abs(move_abs):,.2f} ({move_pct:+.2f}%). "
                "The 80% prediction range is still being calibrated from out-of-sample history."
            ),
        }

    half_width = max(0.0, (range_high - range_low) / 2.0)
    if half_width <= 1e-9:
        return {
            "move_amount": move_abs,
            "move_pct": round(move_pct, 2),
            "strength": "narrow_range",
            "text": f"Expected move is {sign}{currency_symbol}{abs(move_abs):,.2f} ({move_pct:+.2f}%).",
        }

    ratio = abs(move_abs) / half_width
    range_str = f"{currency_symbol}{range_low:,.2f}–{currency_symbol}{range_high:,.2f}"
    half_str = f"{currency_symbol}{half_width:,.2f}"
    from_to = f"{currency_symbol}{current_price:,.2f} to {currency_symbol}{predicted_price:,.2f}"

    if ratio < 0.15:
        strength = "noise"
        text = (
            f"Small move vs typical error: moving from {from_to} is only {move_label} ({move_pct:+.2f}%) "
            f"against an 80% range of {range_str} (±{half_str})."
        )
    elif ratio < 0.50:
        strength = "moderate"
        text = (
            f"Moderate move vs typical error: moving from {from_to} ({sign}{currency_symbol}{abs(move_abs):,.2f}, {move_pct:+.2f}%) "
            f"is {ratio * 100:.0f}% of the ±{half_str} 80% margin ({range_str})."
        )
    else:
        strength = "notable"
        text = (
            f"Notable move vs typical error: moving from {from_to} ({sign}{currency_symbol}{abs(move_abs):,.2f}, {move_pct:+.2f}%) "
            f"is {ratio * 100:.0f}% of the ±{half_str} 80% margin ({range_str}), though daily closes remain noisy."
        )

    return {
        "move_amount": move_abs,
        "move_pct": round(move_pct, 2),
        "ratio_to_half_width": round(ratio, 3),
        "strength": strength,
        "text": text,
    }


def classify_market_regime(candles: Sequence[CandleItem]) -> Dict[str, Any]:
    """Classify the market condition using only candles up to the forecast origin.

    High Volatility takes precedence so every forecast belongs to a single group.
    """
    if len(candles) < 20:
        return {
            "regime": "Sideways",
            "reason": f"Insufficient history ({len(candles)} candles < 20) — defaulted to Sideways.",
            "vol_10": None,
            "vol_60": None,
            "sma20_distance_pct": None,
        }

    closes = np.array([float(c.close) for c in candles], dtype=float)
    returns = np.diff(closes) / np.where(closes[:-1] > 0, closes[:-1], 1.0)

    vol_10 = float(np.std(returns[-10:], ddof=0)) if len(returns) >= 10 else float(np.std(returns, ddof=0))
    baseline_slice = returns[-60:] if len(returns) >= 60 else returns
    vol_60 = float(np.std(baseline_slice, ddof=0))

    sma_20 = float(np.mean(closes[-20:]))
    dist_20 = abs(closes[-1] / sma_20 - 1.0) if sma_20 > 0 else 0.0

    if vol_60 > 0 and vol_10 > 1.25 * vol_60:
        ratio = vol_10 / vol_60
        return {
            "regime": "High Volatility",
            "reason": f"10-session volatility ({vol_10 * 100:.2f}%) is {ratio:.2f}x the {len(baseline_slice)}-session baseline ({vol_60 * 100:.2f}%).",
            "vol_10": round(vol_10, 6),
            "vol_60": round(vol_60, 6),
            "sma20_distance_pct": round(dist_20 * 100.0, 2),
        }

    if dist_20 >= 0.02:
        direction = "above" if closes[-1] >= sma_20 else "below"
        return {
            "regime": "Trending",
            "reason": f"Close is {dist_20 * 100:.2f}% {direction} its 20-session average (threshold: 2.0%).",
            "vol_10": round(vol_10, 6),
            "vol_60": round(vol_60, 6),
            "sma20_distance_pct": round(dist_20 * 100.0, 2),
        }

    return {
        "regime": "Sideways",
        "reason": f"Close is {dist_20 * 100:.2f}% from its 20-session average with normal volatility.",
        "vol_10": round(vol_10, 6),
        "vol_60": round(vol_60, 6),
        "sma20_distance_pct": round(dist_20 * 100.0, 2),
    }


def format_coverage_text(hits: int, total: int, window_label: str = "last") -> str:
    """Return a plain-language statement of observed 80% prediction range coverage."""
    if total == 0:
        return "0 scored forecasts with a saved range yet — range coverage is still being calibrated."
    if total < CALIBRATION_MIN_SAMPLES:
        return (
            f"Actual close fell inside the range on {hits} of {total} scored forecast"
            f"{'' if total == 1 else 's'} (still calibrating — needs at least {CALIBRATION_MIN_SAMPLES})."
        )
    return f"Actual close fell inside the range on {hits} of the {window_label} {total} scored forecasts."


def _format_diff(amount: float, currency_symbol: str) -> str:
    return f"{currency_symbol}{amount:,.4f}" if amount < 10 else f"{currency_symbol}{amount:,.2f}"


def build_takeaway(
    group: str,
    sessions: int,
    model_mae: Optional[float],
    baseline_mae: Optional[float],
    wins: int,
    currency_symbol: str,
) -> str:
    """Generate one plain-language takeaway from actual scored results."""
    if sessions == 0 or model_mae is None or baseline_mae is None:
        return f"No scored forecasts in {group} yet."

    diff = abs(model_mae - baseline_mae)
    label = "all sessions" if group == "All" else f"{group} sessions"
    caveat = f" With only {sessions} scored forecast(s), treat this comparison as preliminary." if sessions < CALIBRATION_MIN_SAMPLES else ""

    if model_mae + 1e-6 < baseline_mae:
        return (
            f"In {label}, QuantX beat the previous-close baseline by {_format_diff(diff, currency_symbol)} per share "
            f"(closer on {wins} of {sessions} sessions).{caveat}"
        )

    if baseline_mae + 1e-6 < model_mae:
        if group == "High Volatility":
            why = "During volatility spikes, sharp single-session moves dominate and short-horizon return models struggle to beat yesterday's close."
        elif group == "Sideways":
            why = "In range-bound markets, daily moves look close to random noise around yesterday's close."
        elif group == "Trending":
            why = "Even in trending stretches, next-day noise is large relative to a single day's drift, so yesterday's close remains a tough baseline."
        else:
            why = "Daily closes behave close to a random walk, so simply repeating today's close beats the model on average."
        return (
            f"In {label}, the previous-close baseline beat QuantX by {_format_diff(diff, currency_symbol)} per share "
            f"(QuantX was closer on {wins} of {sessions} sessions). {why}{caveat}"
        )

    return f"In {label}, QuantX and the previous-close baseline tied on average error ({_format_diff(model_mae, currency_symbol)}).{caveat}"


def summarize_group(
    records: Iterable[Dict[str, Any]],
    group: str,
    currency_symbol: str = "$",
    coverage_window: Optional[int] = 30,
) -> Dict[str, Any]:
    """Aggregate scored forecast records for a single market-condition group."""
    ordered = sorted(records, key=lambda r: str(r["origin"]))
    filtered = ordered if group == "All" else [r for r in ordered if r.get("regime") == group]

    sessions = len(filtered)
    if sessions == 0:
        return {
            "group": group,
            "sessions": 0,
            "model_mae": None,
            "baseline_mae": None,
            "wins": 0,
            "ties": 0,
            "coverage_hits": 0,
            "coverage_total": 0,
            "coverage_pct": None,
            "coverage_text": format_coverage_text(0, 0),
            "worst_origin": None,
            "takeaway": build_takeaway(group, 0, None, None, 0, currency_symbol),
        }

    model_errors = [abs(float(r["actual"]) - float(r["predicted"])) for r in filtered]
    baseline_errors = [abs(float(r["actual"]) - float(r["baseline"])) for r in filtered]
    model_mae = round(sum(model_errors) / sessions, 4)
    baseline_mae = round(sum(baseline_errors) / sessions, 4)
    wins = sum(m + 1e-9 < b for m, b in zip(model_errors, baseline_errors))
    ties = sum(abs(m - b) <= 1e-9 for m, b in zip(model_errors, baseline_errors))

    ranged = [r for r in filtered if r.get("range_low") is not None and r.get("range_high") is not None]
    if coverage_window is not None and len(ranged) > coverage_window:
        ranged = ranged[-coverage_window:]
    coverage_total = len(ranged)
    coverage_hits = sum(
        float(r["range_low"]) - 1e-9 <= float(r["actual"]) <= float(r["range_high"]) + 1e-9
        for r in ranged
    )
    coverage_pct = round((coverage_hits / coverage_total) * 100.0, 1) if coverage_total > 0 else None

    worst_idx = max(range(sessions), key=lambda idx: model_errors[idx])
    worst_origin = str(filtered[worst_idx]["origin"])

    return {
        "group": group,
        "sessions": sessions,
        "model_mae": model_mae,
        "baseline_mae": baseline_mae,
        "wins": wins,
        "ties": ties,
        "coverage_hits": coverage_hits,
        "coverage_total": coverage_total,
        "coverage_pct": coverage_pct,
        "coverage_text": format_coverage_text(coverage_hits, coverage_total),
        "worst_origin": worst_origin,
        "takeaway": build_takeaway(group, sessions, model_mae, baseline_mae, wins, currency_symbol),
    }


def build_scorecard_groups(
    records: List[Dict[str, Any]],
    currency_symbol: str = "$",
    coverage_window: Optional[int] = 30,
) -> Dict[str, Dict[str, Any]]:
    """Build All / Trending / Sideways / High Volatility scorecard summaries."""
    return {
        group: summarize_group(records, group, currency_symbol=currency_symbol, coverage_window=coverage_window)
        for group in REGIME_GROUPS
    }
