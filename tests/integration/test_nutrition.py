"""Three baskets worked out by hand, to be found back exactly in the nutrition marts.

Every expected value is written as the arithmetic one would do on paper: weight bought,
edible share (``seed_foods``), content per 100 g (``seed_ciqual_2025``), size of a serving
(``seed_nutrition_targets``).
"""

from pathlib import Path

import duckdb
import pytest
from receipts import receipt, write

HOUSEHOLD = 2  # set in conftest.py

PLANTS = "2025-01"  # every weight is on the receipt
LIMITS = "2025-02"  # what the guidelines cap
ESTIMATED = "2025-03"  # weights from pieces and prices, and one nobody can tell


@pytest.fixture(scope="module")
def baskets(tmp_path_factory, build_marts):
    source = tmp_path_factory.mktemp("baskets")
    lines = {
        "20250101": [
            ("LENTILLES VERTES 500G", "5.5", 1, None, 2.0, 0),
            ("FLOCONS AVOINE 500G", "5.5", 1, None, 1.5, 0),
            ("CAROTTES AU KILO", "5.5", 1, 1.0, 1.8, 0),
        ],
        "20250214": [
            ("JAMBON SUP 4T 200G", "5.5", 2, None, 6.0, 0),
            ("STEAK HACHE 15% 500G", "5.5", 1, None, 7.0, 0),
            ("BEURRE DOUX 250G", "5.5", 1, None, 3.0, 0),
            ("VIN ROUGE 75CL", "20", 1, None, 5.0, 0),
        ],
        "20250331": [
            ("BANANES X5", "5.5", 1, None, 1.5, 0),
            ("BAGUETTE", "5.5", 2, None, 2.0, 0),
            ("ORANGES 2KG", "5.5", 1, None, 4.0, 0),
            ("ORANGES A PELER", "5.5", 1, None, 3.0, 0),
            ("HUITRES", "5.5", 1, None, 9.0, 0),
        ],
    }
    totals = {day: sum(line[4] for line in bought) for day, bought in lines.items()}
    write(
        source / "receipts",
        [
            receipt(day, lines=bought, paid=totals[day], before=totals[day])
            for day, bought in lines.items()
        ],
    )
    with duckdb.connect(str(build_marts(source)), read_only=True) as connection:
        yield connection


def _servings(connection, month: str) -> dict[tuple[str, str], float]:
    rows = connection.execute(
        "select system, target_key, amount from mart_food_servings where year_month = ?", [month]
    ).fetchall()
    return {(system, key): amount for system, key, amount in rows if amount}


def _energy(connection, month: str) -> float:
    return connection.execute(
        "select sum(energy_kcal) from mart_nutrition where year_month = ?", [month]
    ).fetchone()[0]


def test_basket_with_every_weight_known(baskets):
    lentils, oats, carrots = 500, 500, 1000 * 0.89  # peeled
    assert _energy(baskets, PLANTS) == pytest.approx(lentils * 3.27 + oats * 3.66 + carrots * 0.302)
    assert _servings(baskets, PLANTS) == pytest.approx(
        {
            ("daily_dozen", "beans"): lentils * 2.6 / 100,  # 13 servings once cooked
            ("daily_dozen", "whole_grains"): oats / 50,
            ("daily_dozen", "other_vegetables"): carrots / 90,
            ("pnns", "legumes"): 13,
            ("pnns", "whole_grains"): 10,
            ("pnns", "fruit_veg"): carrots / 80,
            ("pnns", "fibre"): lentils * 0.163 + oats * 0.112 + carrots * 0.029,
            ("pnns", "salt"): oats * 0.00011 + carrots * 0.0012,
            ("eu_reference", "sugars"): lentils * 0.011 + oats * 0.0104 + carrots * 0.0485,
            ("eu_reference", "saturated_fat"): lentils * 0.0024 + oats * 0.0137,
        }
    )


def test_basket_of_what_should_be_limited(baskets):
    ham, mince, butter, wine = 2 * 200, 500, 250, 750
    # Wine feeds the alcohol benchmark only: neither energy, nor sugars, nor salt.
    assert _energy(baskets, LIMITS) == pytest.approx(ham * 1.13 + mince * 2.15 + butter * 7.31)
    assert _servings(baskets, LIMITS) == pytest.approx(
        {
            ("pnns", "processed_meat"): 400,
            ("pnns", "red_meat"): 500,
            ("pnns", "alcohol"): wine * 0.104 / 10,  # 7.8 standard drinks in a bottle
            ("pnns", "salt"): ham * 0.0187 + mince * 0.001 + butter * 0.00056,
            ("eu_reference", "sugars"): ham * 0.0069 + butter * 0.0073,
            ("eu_reference", "saturated_fat"): ham * 0.011 + mince * 0.0686 + butter * 0.58,
        }
    )


def test_basket_with_estimated_weights(baskets):
    bananas = 5 * 118
    baguettes = 2 * 250
    weighed_oranges = 2000 * 0.73
    priced_oranges = weighed_oranges / 4.0 * 3.0  # 3 € of oranges at the price of the others
    oranges = weighed_oranges + priced_oranges
    assert _energy(baskets, ESTIMATED) == pytest.approx(
        bananas * 0.876 + baguettes * 2.73 + oranges * 0.42
    )
    servings = _servings(baskets, ESTIMATED)
    assert servings["daily_dozen", "other_fruit"] == pytest.approx((bananas + oranges) / 150)
    assert servings["pnns", "fruit_veg"] == pytest.approx((bananas + oranges) / 80)
    spend = baskets.execute(
        "select weight_source, sum(spend) from mart_nutrition where year_month = ? group by 1",
        [ESTIMATED],
    ).fetchall()
    # The oysters have no nutrition profile: said, and counted for nothing.
    assert dict(spend) == {"piece": 3.5, "measured": 4.0, "price": 3.0, "unknown": 9.0}


def test_rates_are_per_person_and_per_day(baskets):
    rate, target, days = baskets.execute(
        """select per_person_per_day, target_per_day, days from mart_food_servings
           where year_month = ? and target_key = 'legumes'""",
        [PLANTS],
    ).fetchone()
    assert (days, target) == (31, pytest.approx(2 / 7))
    assert rate == pytest.approx(13 / 31 / HOUSEHOLD)


def test_every_benchmark_has_its_source(baskets):
    rows = baskets.execute(
        "select target_key, source_url, is_measurable from dim_nutrition_targets"
    ).fetchall()
    assert len(rows) == 26
    assert all(url.startswith("https://") for _, url, _ in rows)
    # Spices, drinks and exercise cannot be read on a receipt, and are never shown as 0.
    hidden = {key for key, _, measurable in rows if not measurable}
    assert hidden == {"spices", "beverages", "exercise"}
    assert baskets.execute(
        "select count(*) from mart_food_servings where list_contains(?, target_key)", [[*hidden]]
    ).fetchone() == (0,)


def test_refunds_take_back_what_they_brought(tmp_path: Path, build_marts):
    bought = ("LENTILLES VERTES 500G", "5.5", 1, None, 2.0, 0)
    returned = ("LENTILLES VERTES 500G", "5.5", -1, None, -2.0, 0)
    write(
        tmp_path / "receipts",
        [
            receipt("20250101", lines=[bought, bought], paid=4, before=4),
            receipt("20250102", lines=[returned], paid=-2, before=-2),
        ],
    )
    with duckdb.connect(str(build_marts(tmp_path)), read_only=True) as connection:
        assert _servings(connection, "2025-01")["pnns", "legumes"] == pytest.approx(13)
