"""Where the spending is heading: this month's end, then the next three months.

Grocery spending is noisy, so the method is not assumed but *chosen*: each candidate is
replayed on the past (forecast month t from what was known before t) and the one with the
smallest average error wins. The 80% interval comes from those same replayed errors, not
from a textbook formula: if the past was hard to predict, the interval is wide.

A seasonal candidate only competes from 24 complete months on: with less, one unusual
December would pass for a season.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

import numpy as np
import pandas as pd

HORIZON = 3
SEASONAL_MONTHS = 24
MIN_HISTORY = 6
MAX_REPLAYS = 18
INTERVAL = (10, 90)
UNUSUAL_SCORE = 3.5  # the usual cut-off for this score (Iglewicz and Hoaglin, 1993)
UNUSUAL_WINDOW = 12

Method = Callable[[np.ndarray, int], float]


def _mean_of(months: int) -> Method:
    return lambda past, ahead: float(past[-months:].mean())


def _seasonal(past: np.ndarray, ahead: int) -> float:
    """Average of the last year, corrected half-way by how that calendar month compares.

    Half-way because two or three Decembers only say so much.
    """
    level = past[-12:].mean()
    same_month = past[len(past) - 1 + ahead - 12 :: -12] if ahead <= 12 else past[:0]
    if not len(same_month) or not past.mean():
        return float(level)
    return float(level * (1 + 0.5 * (same_month.mean() / past.mean() - 1)))


def methods(month_count: int) -> dict[str, Method]:
    """Candidates that ``month_count`` months of history can support."""
    candidates = {"mean_3m": _mean_of(3), "mean_6m": _mean_of(6)}
    if month_count >= 12:
        candidates["mean_12m"] = _mean_of(12)
    if month_count >= SEASONAL_MONTHS:
        candidates["seasonal"] = _seasonal
    return candidates


def forecast_months(history: Sequence[float], horizon: int = HORIZON) -> pd.DataFrame:
    """Forecast the ``horizon`` months after ``history`` (complete months, oldest first).

    Columns: ``ahead``, ``method``, ``expected``, ``low``, ``high``, ``typical_error``
    (mean absolute error on the replayed months) and ``replays``.
    """
    values = np.asarray(history, dtype=float)
    if len(values) < MIN_HISTORY + 3:
        return pd.DataFrame()
    errors = {
        name: _replay(values, method, 1)
        for name, method in methods(len(values)).items()
        if len(values) > (SEASONAL_MONTHS if name == "seasonal" else MIN_HISTORY)
    }
    # Same months for everyone, or a method tried on calmer months would win unfairly.
    common = min(len(e) for e in errors.values())
    best = min(errors, key=lambda name: np.abs(errors[name][-common:]).mean())
    method = methods(len(values))[best]
    rows = []
    for ahead in range(1, horizon + 1):
        replayed = _replay(values, method, ahead)
        expected = method(values, ahead)
        low, high = np.percentile(replayed, INTERVAL)
        rows.append(
            {
                "ahead": ahead,
                "method": best,
                "expected": expected,
                "low": max(0.0, expected + min(low, 0)),
                "high": expected + max(high, 0),
                "typical_error": float(np.abs(replayed).mean()),
                "replays": len(replayed),
            }
        )
    return pd.DataFrame(rows)


def _replay(values: np.ndarray, method: Method, ahead: int) -> np.ndarray:
    """Actual minus forecast, for the latest months that had enough history before them."""
    enough = SEASONAL_MONTHS if method is _seasonal else MIN_HISTORY
    first = max(enough, len(values) - MAX_REPLAYS - ahead + 1)
    return np.array(
        [
            values[known - 1 + ahead] - method(values[:known], ahead)
            for known in range(first, len(values) - ahead + 1)
        ]
    )


def forecast_month_end(
    spent_by_day: Sequence[Sequence[float]], spent_so_far: float, day: int
) -> dict[str, float] | None:
    """End of the current month: spent so far, plus what usually comes after ``day``.

    ``spent_by_day`` has, for each past complete month, its 31 daily totals.
    """
    rest = np.array([sum(days[day:]) for days in spent_by_day[-UNUSUAL_WINDOW:]])
    if len(rest) < MIN_HISTORY:
        return None
    low, high = np.percentile(rest, INTERVAL)
    return {
        "expected": spent_so_far + float(np.median(rest)),
        "low": spent_so_far + float(low),
        "high": spent_so_far + float(high),
        "typical_error": float(np.abs(rest - np.median(rest)).mean()),
        "replays": len(rest),
    }


def unusual_scores(history: Sequence[float]) -> np.ndarray:
    """Distance of each month from the 12 before it, in robust standard deviations.

    Median and median absolute deviation, so that one unusual month does not hide the
    next. NaN for the first ``MIN_HISTORY`` months: nothing to compare them with yet.
    """
    values = np.asarray(history, dtype=float)
    scores = np.full(len(values), np.nan)
    for index in range(MIN_HISTORY, len(values)):
        past = values[max(0, index - UNUSUAL_WINDOW) : index]
        spread = 1.4826 * np.median(np.abs(past - np.median(past)))
        if spread > 0:
            scores[index] = (values[index] - np.median(past)) / spread
    return scores
