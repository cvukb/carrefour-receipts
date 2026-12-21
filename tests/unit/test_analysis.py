"""Price index and forecast on series whose answer is known."""

import numpy as np
import pandas as pd
import pytest

from carrefour_receipts_api.analysis.forecast import (
    forecast_month_end,
    forecast_months,
    unusual_scores,
)
from carrefour_receipts_api.analysis.prices import quarterly_index, yearly_inflation

pytestmark = pytest.mark.fast


def _lines(months: int, monthly_rate: float, products: int = 30) -> pd.DataFrame:
    """Every product each month, its price growing at the same rate, quantities varying."""
    rng = np.random.default_rng(1)
    rows = []
    for product in range(products):
        price = 1 + product / 5
        for month in range(months):
            quantity = int(rng.integers(1, 5))
            spend = price * (1 + monthly_rate) ** month * quantity
            rows.append((f"P{product}", month, spend, quantity))
    return pd.DataFrame(rows, columns=["product_label", "period", "spend", "quantity"])


def test_yearly_inflation_recovers_a_uniform_rise():
    result = yearly_inflation(_lines(30, 0.005), 0, 29)
    assert list(result["period"]) == list(range(23, 30))
    assert result["inflation"].tolist() == pytest.approx([1.005**12 - 1] * 7, abs=0.004)
    assert (result["basket_share"] == 1).all()
    assert (result["inflation_low"] <= result["inflation"]).all()
    assert (result["inflation_high"] >= result["inflation"]).all()


def test_switching_to_a_cheaper_product_is_not_deflation():
    lines = _lines(24, 0.0)
    cheap = lines["product_label"].isin([f"P{n}" for n in range(15)])
    # The second year only buys the cheap half, in larger quantities.
    second = lines["period"] >= 12
    lines = lines[~second | cheap].copy()
    lines.loc[second & cheap, ["spend", "quantity"]] *= 3
    assert yearly_inflation(lines, 0, 23)["inflation"].iloc[0] == pytest.approx(0, abs=1e-9)


def test_another_pack_under_the_same_label_is_left_out():
    lines = _lines(24, 0.0)
    other_pack = (lines["product_label"] == "P7") & (lines["period"] >= 12)
    lines.loc[other_pack, "spend"] *= 6
    result = yearly_inflation(lines, 0, 23).iloc[0]
    assert result["inflation"] == pytest.approx(0, abs=1e-9)
    assert result["product_count"] == 29
    assert result["basket_share"] < 1  # and the share compared says so


def test_quarterly_index_survives_products_coming_and_going():
    lines = _lines(8, 0.01)
    number = lines["product_label"].str[1:].astype(int)
    lines = lines[(number + lines["period"]) % 3 > 0]  # each product misses a third
    index = quarterly_index(lines).set_index("period")["price_index"]
    assert index.tolist() == pytest.approx([100 * 1.01**t for t in range(8)], rel=1e-6)


def test_too_few_products_give_no_index():
    assert yearly_inflation(_lines(30, 0.01, products=5), 0, 29).empty
    assert quarterly_index(_lines(8, 0.01, products=5)).empty


def test_forecast_finds_the_season_only_with_enough_history():
    season = [100.0] * 11 + [300.0]
    long = forecast_months(season * 4)
    assert long["method"].unique().tolist() == ["seasonal"]
    assert forecast_months((season * 2)[:20])["method"].iloc[0] != "seasonal"
    # After November, December stands out from January.
    nearly = forecast_months((season * 4)[:-1])
    assert nearly["expected"].iloc[0] > 1.3 * nearly["expected"].iloc[1]


def test_forecast_interval_reflects_past_errors():
    calm = forecast_months([500.0] * 20)
    assert calm[["expected", "low", "high"]].to_numpy().tolist() == [[500.0] * 3] * 3
    rng = np.random.default_rng(3)
    noisy = forecast_months(500 + rng.normal(0, 100, 40))
    assert ((noisy["high"] - noisy["low"]) > 150).all()
    assert forecast_months([500.0] * 5).empty


def test_interval_covers_about_what_it_promises():
    rng = np.random.default_rng(5)
    hits = []
    for _ in range(150):
        series = 500 + rng.normal(0, 100, 37)
        first = forecast_months(series[:-1]).iloc[0]
        hits.append(first["low"] <= series[-1] <= first["high"])
    assert 0.65 <= np.mean(hits) <= 0.92  # 80% intended


def test_month_end_adds_the_usual_remainder():
    days = [[10.0] * 31 for _ in range(8)]
    result = forecast_month_end(days, 150.0, 21)
    assert result["expected"] == result["low"] == result["high"] == 250.0
    assert forecast_month_end(days[:3], 150.0, 21) is None


def test_unusual_month_is_flagged_without_hiding_the_next():
    history = [100, 110, 90, 105, 95, 100, 100, 400, 100, 380]
    scores = unusual_scores(history)
    assert np.isnan(scores[:6]).all()
    assert scores[7] > 10 and scores[9] > 10 and abs(scores[8]) < 1
