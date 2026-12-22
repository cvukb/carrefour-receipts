"""The marts against answers known in advance, on databases built by the real pipeline."""

from pathlib import Path

import duckdb
import pytest
from receipts import receipt, write


@pytest.fixture(scope="module")
def demo(demo_db: Path):
    with duckdb.connect(str(demo_db), read_only=True) as connection:
        yield connection


def test_every_demo_purchase_adds_up(demo):
    rows, reconciled = demo.execute(
        "select count(*), count(*) filter (is_reconciled) from mart_purchase_reconciliation"
    ).fetchone()
    assert rows == reconciled > 200


def test_loyalty_coverage_tells_known_from_unknown(demo):
    coverage = dict(
        demo.execute(
            "select coverage, count(*) from mart_loyalty_coverage group by 1 order by 1"
        ).fetchall()
    )
    # 36 months: 12 extracted (one without any operation), 3 where nothing is reported,
    # the rest summed from the receipts, last month included.
    assert coverage == {"operations": 11, "operations_empty": 1, "receipts": 21, "unknown": 3}
    # The receipts give the same figure as the history, but for the 5 € bonus.
    gaps = demo.execute(
        "select round(earned_gap, 2) from mart_loyalty_coverage where abs(earned_gap) > 0.005"
    ).fetchall()
    assert gaps == [(5.0,)]
    assert demo.execute(
        "select max(abs(burned_gap)) < 0.005 from mart_loyalty_coverage"
    ).fetchone() == (True,)


def test_spent_cagnotte_comes_from_the_payments_not_the_history(tmp_path, build_marts):
    """A history without the spend must not hide what the receipts paid with the cagnotte."""
    write(
        tmp_path / "receipts",
        [
            receipt(
                "20240305",
                lines=[("PAIN", "5.5", 1, None, 10, 0)],
                before=10,
                paid=10,
                payments=[("Carte PASS", 6), ("Cagnotte fidélité", 4)],
            )
        ],
    )
    month = {
        "_id": "202403",
        "history": [
            {
                "operationId": "64070450009",
                "date": "2024-03-05",
                "store": "S",
                "earned": 0.5,
                "burned": 0.0,
                "canceled": False,
            }
        ],
    }
    write(tmp_path / "loyalty", [month])
    with duckdb.connect(str(build_marts(tmp_path)), read_only=True) as connection:
        assert connection.execute(
            "select coverage, burned_amount, burned_history, burned_gap from mart_loyalty_coverage"
        ).fetchall() == [("operations", 4.0, 0.0, -4.0)]
        assert connection.execute(
            "select loyalty_burned from mart_monthly_overview"
        ).fetchall() == [(4.0,)]


def test_cancelled_orders_and_refunds_are_not_purchases(demo):
    assert demo.execute(
        "select count(*) from int_purchases where purchase_id = '200000005'"
    ).fetchone() == (0,)
    trips, refunds, counted = demo.execute(
        """select count(*) filter (not is_return), count(*) filter (is_return),
                  (select sum(purchase_count) from mart_monthly_spend) from int_purchases"""
    ).fetchone()
    assert refunds > 0
    assert counted == trips


def test_drive_counts_what_was_delivered(demo):
    # Short deliveries, multi-buys and bag deposits all happen in the demo orders.
    requested, delivered = demo.execute(
        "select sum(quantity_requested), sum(quantity) from fct_order_lines"
    ).fetchone()
    assert delivered < requested
    assert demo.execute(
        "select count(*) from int_purchase_lines where product_label like 'SACS REUTIL%'"
    ).fetchone() == (0,)


def test_known_inflation_is_recovered(demo):
    """The generator raises every price by 4% a year; half a point of error is allowed."""
    rows = demo.execute(
        """select inflation, inflation_low, inflation_high, basket_share, insee_inflation
           from mart_inflation"""
    ).fetchall()
    assert len(rows) == 12  # one per month end with two complete years behind it
    for inflation, low, high, share, insee in rows:
        assert inflation == pytest.approx(0.04, abs=0.005)
        assert low <= inflation <= high
        assert share > 0.95
        assert insee is not None
    first, last, quarters = demo.execute(
        """select min_by(price_index, quarter_start), max_by(price_index, quarter_start),
                  count(*) from mart_price_index"""
    ).fetchone()
    assert first == 100
    assert (last / first) ** (4 / (quarters - 1)) - 1 == pytest.approx(0.04, abs=0.005)


def test_spending_change_is_fully_explained(demo):
    # That the effects add up to the cent is a dbt test; here, that they mean something.
    change = dict(
        demo.execute(
            """select effect, sum(amount) from mart_spend_change
               where window_month = (select max(window_month) from mart_spend_change)
               group by effect"""
        ).fetchall()
    )
    total, before = demo.execute(
        """select max(total_now), max(total_before) from mart_spend_change
           where window_month = (select max(window_month) from mart_spend_change)"""
    ).fetchone()
    assert sum(change.values()) == pytest.approx(total - before, abs=0.01)
    # Prices rose by 4%: on the spending of an average year, that is the price effect.
    assert change["price"] == pytest.approx(0.04 * (total + before) / 2, rel=0.2)
    assert abs(change.get("assortment", 0)) < 0.02 * total  # the demo range never changes


def test_overview_keeps_unknown_loyalty_unknown(demo):
    unknown, zeros = demo.execute(
        """select count(*) filter (loyalty_earned is null), count(*) filter (loyalty_earned = 0)
           from mart_monthly_overview"""
    ).fetchone()
    assert (unknown, zeros) == (3, 1)
    assert demo.execute(
        "select count(*) filter (not is_complete), max(year_month) from mart_monthly_overview"
    ).fetchone() == (1, "2025-12")


def test_checkout_discounts_split_into_promotions_and_coupons(demo):
    total, promotions, coupons, in_receipts = demo.execute(
        """select sum(immediate_discount), sum(promotion_discount), sum(coupon_discount),
                  (select sum(coupon_amount) from stg_receipt_coupons)
           from mart_monthly_overview"""
    ).fetchone()
    assert coupons > 0 and promotions > 0
    assert coupons == pytest.approx(in_receipts)
    assert promotions + coupons == pytest.approx(total)


def test_vouchers_bought_at_a_discount_are_a_saving(demo):
    paid, saved = demo.execute(
        "select sum(voucher_payment), sum(voucher_saving) from mart_monthly_overview"
    ).fetchone()
    assert paid > 0
    assert saved == pytest.approx(0.05 * paid, abs=0.2)  # rounded to the cent every month


def test_forecast_starts_from_what_is_already_spent(demo):
    rows = demo.execute(
        """select horizon, expected, low, high, spent_so_far from mart_spend_forecast
           order by horizon"""
    ).fetchall()
    assert [row[0] for row in rows] == [0, 1, 2, 3]
    assert all(low <= expected <= high for _, expected, low, high, _ in rows)
    assert rows[0][1] >= rows[0][4] > 0


def test_decimals_after_integers_are_kept(tmp_path, build_marts):
    """dlt types a column on its first value: -1.5 after a 0 used to vanish silently."""
    write(
        tmp_path / "receipts",
        [
            receipt("20240101", lines=[("PAIN", "5.5", 1, None, 2, 0)], paid=2, before=2),
            receipt(
                "20240202",
                lines=[("PAIN", "5.5", 1, None, 10.5, -0.75), ("LAIT", "5.5", 1, None, 1, 0)],
                before=11.5,
                immediate=-1.25,
                coupons=(0, -0.5),
                deferred=0.35,
                paid=10.25,
                payments=[("Carte PASS", 10), ("Cagnotte fidélité", 0.25)],
            ),
        ],
    )
    # No order and no loyalty at all: the build must still go through.
    with duckdb.connect(str(build_marts(tmp_path)), read_only=True) as connection:
        assert connection.execute(
            """select total_immediate_discount, total_deferred_discount, loyalty_payment,
                      card_payment from fct_receipts order by receipt_date desc limit 1"""
        ).fetchone() == (1.25, 0.35, 0.25, 10)
        assert connection.execute(
            "select sum(coupon_amount) from stg_receipt_coupons"
        ).fetchone() == (0.5,)
        assert connection.execute(
            "select bool_and(is_reconciled) from mart_purchase_reconciliation"
        ).fetchone() == (True,)
        # Local time is kept: 23:30 does not slip to the next day.
        assert connection.execute(
            "select strftime(max(transaction_at), '%Y-%m-%d %H:%M') from fct_receipts"
        ).fetchone() == ("2024-02-02 23:30",)
        # Nothing mentions the cagnotte in January: unknown, not zero.
        assert connection.execute(
            "select year_month, coverage, earned_amount from mart_loyalty_coverage"
        ).fetchall() == [("2024-01", "unknown", None), ("2024-02", "receipts", 0.35)]


def test_databases_loaded_before_the_fix_are_repaired(tmp_path, build_marts):
    """Decimals already sent to a variant column are merged back by the staging models."""
    write(
        tmp_path / "receipts",
        [receipt("20240101", lines=[("PAIN", "5.5", 1, None, 2, 0)], paid=2, before=2)],
    )
    db = build_marts(tmp_path)
    with duckdb.connect(str(db)) as connection:
        table = "raw.receipts"
        column = "attributes__total_amount_deferred_discount"
        connection.execute(f"alter table {table} add column {column}__v_double double")
        connection.execute(f"update {table} set {column} = null, {column}__v_double = 4.2")
    _dbt_run(db, tmp_path)
    with duckdb.connect(str(db), read_only=True) as connection:
        assert connection.execute(
            "select total_deferred_discount from stg_receipts"
        ).fetchone() == (4.2,)


def _dbt_run(db: Path, workdir: Path) -> None:
    import os
    import subprocess
    import sys

    subprocess.run(
        [Path(sys.executable).parent / "dbt", "run", "--profiles-dir", ".", "-s", "stg_receipts"]
        + ["--target-path", workdir / "target", "--log-path", workdir / "logs"],
        cwd=Path(__file__).resolve().parents[2] / "transform",
        env={**os.environ, "DUCKDB_PATH": str(db)},
        check=True,
        capture_output=True,
    )
