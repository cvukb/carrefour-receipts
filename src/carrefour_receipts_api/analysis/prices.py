"""Personal inflation: how the price of *the same products* moved, one shopper's basket.

Every product is only ever compared with itself, on its shelf price (before discounts),
so buying cheaper brands or more promotions does not count as deflation: those effects
are measured apart, in ``mart_spend_change``.

- :func:`yearly_inflation` - the headline: 12 months against the 12 before, on the
  products bought in both (Törnqvist index: each product weighs its share of the spend).
- :func:`quarterly_index` - the trend. Products come and go, and chaining quarter after
  quarter drifts when few products match; a time-product regression uses every product
  seen in at least two quarters at once instead.

A personal basket is a small sample, so both give an 80% interval, from resampling the
products. ``MAX_RATIO`` drops price ratios beyond 2: under one truncated label, that is a
different pack rather than a price rise.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

MAX_RATIO = 2.0
RESAMPLES = 300
INTERVAL = (10, 90)
SEED = 20
MIN_PRODUCTS = 10

LINE_COLUMNS = ["product_label", "period", "spend", "quantity"]


def yearly_inflation(lines: pd.DataFrame, first: int, last: int) -> pd.DataFrame:
    """Inflation over each 12-month window that has a full year before it.

    ``lines`` has ``LINE_COLUMNS``, with ``period`` a month number (year * 12 + month);
    ``first`` and ``last`` are the first and last complete months.
    """
    rows = []
    for end in range(first + 23, last + 1):
        now = _by_product(lines, end - 11, end)
        before = _by_product(lines, end - 23, end - 12)
        both = now.join(before, lsuffix="_now", rsuffix="_before", how="inner")
        ratio = both["price_now"] / both["price_before"]
        both, ratio = both[_plausible(ratio)], ratio[_plausible(ratio)]
        if len(both) < MIN_PRODUCTS:
            continue
        shares = np.stack([both["spend_now"].to_numpy(), both["spend_before"].to_numpy()])
        logs = np.log(ratio.to_numpy())
        low, high = np.percentile(
            [_tornqvist(logs, shares, weights) for weights in _resampling(len(both))], INTERVAL
        )
        rows.append(
            {
                "period": end,
                "inflation": _tornqvist(logs, shares, np.ones(len(both))),
                "inflation_low": low,
                "inflation_high": high,
                "product_count": len(both),
                "basket_share": both["spend_now"].sum() / now["spend"].sum(),
                "basket_share_before": both["spend_before"].sum() / before["spend"].sum(),
            }
        )
    return pd.DataFrame(rows)


def quarterly_index(lines: pd.DataFrame) -> pd.DataFrame:
    """Price level per ``period`` (any integer period), 100 in the first one."""
    prices = lines.groupby(["product_label", "period"], as_index=False)[["spend", "quantity"]].sum()
    prices = prices[(prices["spend"] > 0) & (prices["quantity"] > 0)]
    total = prices.groupby("period")["spend"].sum()
    prices["log_price"] = np.log(prices["spend"] / prices["quantity"])
    usual = prices.groupby("product_label")["log_price"].transform("median")
    prices = prices[(prices["log_price"] - usual).abs() < np.log(MAX_RATIO)]
    seen = prices.groupby("product_label")["period"].transform("nunique")
    prices = prices[seen > 1].reset_index(drop=True)
    if prices["product_label"].nunique() < MIN_PRODUCTS:
        return pd.DataFrame()
    used = prices.groupby("period")["spend"].agg(["sum", "size"])
    products = pd.Categorical(prices["product_label"]).codes
    periods = used.index.to_numpy()
    time = np.searchsorted(periods, prices["period"].to_numpy())
    share = (prices["spend"] / prices.groupby("period")["spend"].transform("sum")).to_numpy()
    logs = prices["log_price"].to_numpy()
    level = _time_product_level(products, time, logs, share)
    draws = [
        _time_product_level(products, time, logs, share * weights[products])
        for weights in _resampling(int(products.max()) + 1)
    ]
    low, high = np.nanpercentile(draws, INTERVAL, axis=0)
    return pd.DataFrame(
        {
            "period": periods,
            "price_index": 100 * np.exp(level),
            "index_low": 100 * np.exp(low),
            "index_high": 100 * np.exp(high),
            "product_count": used["size"].to_numpy(),
            "basket_share": (used["sum"] / total.loc[periods]).to_numpy(),
        }
    )


def _by_product(lines: pd.DataFrame, start: int, end: int) -> pd.DataFrame:
    window = lines[lines["period"].between(start, end)]
    totals = window.groupby("product_label")[["spend", "quantity"]].sum()
    totals = totals[(totals["spend"] > 0) & (totals["quantity"] > 0)]
    return totals.assign(price=totals["spend"] / totals["quantity"])


def _plausible(ratio: pd.Series) -> pd.Series:
    return ratio.between(1 / MAX_RATIO, MAX_RATIO)


def _tornqvist(logs: np.ndarray, spends: np.ndarray, weights: np.ndarray) -> float:
    weighted = spends * weights
    shares = (weighted / weighted.sum(axis=1, keepdims=True)).mean(axis=0)
    return float(np.exp((shares * logs).sum()) - 1)


def _resampling(count: int) -> np.ndarray:
    """How many times each product is drawn, for every resample."""
    rng = np.random.default_rng(SEED)
    return rng.multinomial(count, np.full(count, 1 / count), size=RESAMPLES).astype(float)


def _time_product_level(
    products: np.ndarray, time: np.ndarray, logs: np.ndarray, weights: np.ndarray
) -> np.ndarray:
    """Weighted regression of log price on product and period; the first period is 0."""
    kept = weights > 0
    products, time, logs, weights = products[kept], time[kept], logs[kept], weights[kept]
    count = time.max() + 1
    dummies = np.zeros((len(time), count))
    dummies[np.arange(len(time)), time] = 1
    # Sweep the product effects out: compare each price with its product's own average.
    size = np.bincount(products, weights)
    size[size == 0] = 1

    def centred(values: np.ndarray) -> np.ndarray:
        return values - (np.bincount(products, weights * values) / size)[products]

    design = np.stack([centred(dummies[:, t]) for t in range(1, count)], axis=1)
    root = np.sqrt(weights)
    level = np.linalg.lstsq(design * root[:, None], centred(logs) * root, rcond=None)[0]
    return np.concatenate([[0.0], level])
