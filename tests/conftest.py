"""Shared fixtures: real databases built by the real pipeline, on fictional data."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]


def _build(workdir: Path, source: Path) -> Path:
    """Load ``source`` (receipts/, loyalty/, orders/) then run every dbt model and test."""
    from carrefour_receipts_api.elt.load import load_all

    for kind in ("receipts", "loyalty", "orders"):
        (source / kind).mkdir(parents=True, exist_ok=True)
    db = workdir / "marts.duckdb"
    load_all(
        source_dir=source / "receipts",
        loyalty_dir=source / "loyalty",
        orders_dir=source / "orders",
        db_path=str(db),
        dataset="raw",
        pipelines_dir=workdir / "dlt",
    )
    # A separate process: dbt keeps global state and its own DuckDB connection.
    result = subprocess.run(
        [Path(sys.executable).parent / "dbt", "build", "--profiles-dir", "."]
        + ["--target-path", workdir / "target", "--log-path", workdir / "logs"],
        cwd=REPO_ROOT / "transform",
        env={
            **os.environ,
            "DUCKDB_PATH": str(db),
            # Never the developer's own decisions file or settings.
            "PRODUCT_LABELS_FILE": str(workdir / "labels.csv"),
            "GIFT_VOUCHER_DISCOUNT_PERCENT": "5",
            "HOUSEHOLD_SIZE": "2",
        },
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout[-4000:]
    return db


@pytest.fixture(scope="session")
def build_marts(tmp_path_factory: pytest.TempPathFactory) -> Callable[[Path], Path]:
    """``build_marts(source_dir)`` -> path of a database with every mart built."""
    pytest.importorskip("dbt.adapters.duckdb")
    return lambda source: _build(tmp_path_factory.mktemp("marts"), source)


@pytest.fixture(scope="session")
def demo_db(tmp_path_factory: pytest.TempPathFactory, build_marts) -> Path:
    """Three fictional years with known inflation, loyalty gaps and a cancelled order."""
    from carrefour_receipts_api.demo_data import generate

    source = tmp_path_factory.mktemp("demo")
    generate(source)
    return build_marts(source)


@pytest.fixture(scope="session")
def fixtures_db(tmp_path_factory: pytest.TempPathFactory, build_marts) -> Path:
    """The handful of anonymised documents of ``tests/fixtures``: too few for any trend."""
    source = tmp_path_factory.mktemp("fixtures")
    shutil.copytree(REPO_ROOT / "tests" / "fixtures", source, dirs_exist_ok=True)
    return build_marts(source)
