"""The marts against answers known in advance, on databases built by the real pipeline."""

import json
from pathlib import Path

import duckdb
import pytest


@pytest.fixture(scope="module")
def demo(demo_db: Path):
    with duckdb.connect(str(demo_db), read_only=True) as connection:
        yield connection


def _receipt(day: str, *, lines, paid, before, immediate=0, coupons=(), deferred=0, payments=()):
    return {
        "id": f"s_{day}_{paid}",
        "attributes": {
            "dateKey": day,
            "storeName": "S",
            "transactionDate": f"{day[:4]}-{day[4:6]}-{day[6:]}T23:30:01",
            "totalPaidAmount": paid,
            "totalAmountBeforeDiscount": before,
            "totalAmountImmediateDiscount": immediate,
            "totalAmountDeferredDiscount": deferred,
            "paymentInfo": [
                {"choice": c, "type": "0", "amount": a} for c, a in payments or [("CB", paid)]
            ],
            "products": {
                "product": [
                    {
                        "label": label,
                        "vatPercentage": vat,
                        "quantity": quantity,
                        "weight": weight,
                        "unitPrice": total,
                        "totalPrice": total,
                        "immediateDiscount": discount,
                    }
                    for label, vat, quantity, weight, total, discount in lines
                ],
                "coupon": [{"label": "Coupon", "immediateDiscount": c} for c in coupons],
            },
        },
    }


def _write(directory: Path, docs) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    for number, doc in enumerate(docs):
        (directory / f"{number}.json").write_text(json.dumps(doc), encoding="utf-8")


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


def test_decimals_after_integers_are_kept(tmp_path, build_marts):
    """dlt types a column on its first value: -1.5 after a 0 used to vanish silently."""
    _write(
        tmp_path / "receipts",
        [
            _receipt("20240101", lines=[("PAIN", "5.5", 1, None, 2, 0)], paid=2, before=2),
            _receipt(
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
    _write(
        tmp_path / "receipts",
        [_receipt("20240101", lines=[("PAIN", "5.5", 1, None, 2, 0)], paid=2, before=2)],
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
