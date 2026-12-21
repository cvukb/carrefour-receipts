"""Fidélité operations as the API really sends them: spends without id, repeated entries."""

from __future__ import annotations

import json
import shutil
from collections.abc import Callable
from pathlib import Path

import duckdb

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


def _operation(day: str, earned: float = 0, burned: float = 0, op_id: str | None = None) -> dict:
    operation = {
        "date": f"{day}T10:00:00+01:00",
        "store": "Testville",
        "earned": earned,
        "burned": burned,
        "canceled": False,
    }
    return {**operation, "operationId": op_id} if op_id else operation


def test_spends_without_id_are_all_kept_and_repeats_count_once(
    tmp_path: Path, build_marts: Callable[[Path], Path]
) -> None:
    game = _operation("2026-03-17", earned=0.5, op_id="1001")
    history = [
        game,
        game,  # listed twice by the API
        _operation("2026-03-20", burned=-4.0),
        _operation("2026-03-20", burned=-4.0),  # two alike spends: nothing to tell them apart
        _operation("2026-03-21", burned=-2.5),
    ]
    month = tmp_path / "loyalty" / "loyalty_202603.json"
    month.parent.mkdir()
    # The marts need at least one purchase.
    shutil.copytree(FIXTURES / "receipts", tmp_path / "receipts")
    month.write_text(json.dumps({"_id": "202603", "history": history}), encoding="utf-8")

    with duckdb.connect(str(build_marts(tmp_path)), read_only=True) as db:
        rows, ids, earned, burned = db.execute(
            "select count(*), count(distinct loyalty_operation_id), sum(earned_amount),"
            " sum(burned_amount) from main.stg_loyalty"
        ).fetchone()

    assert (rows, ids) == (4, 4)
    assert (earned, burned) == (0.5, 10.5)
