"""The backup keeps the extractions and the database, never the credentials."""

import stat
import zipfile
from datetime import datetime

import duckdb
import pytest

from carrefour_receipts_api import config
from carrefour_receipts_api.backup import backup


def test_backup_takes_data_and_leaves_credentials(tmp_path, monkeypatch):
    data = tmp_path / "data"
    for name in ("receipt.json", "cookies.txt", "secrets.yml", "browser_profile/state.json"):
        (data / name).parent.mkdir(parents=True, exist_ok=True)
        (data / name).write_text("{}")
    database = tmp_path / "carrefour.duckdb"
    duckdb.connect(str(database)).close()
    for setting in ("RECEIPTS_SOURCE_DIR", "LOYALTY_SOURCE_DIR", "ORDERS_SOURCE_DIR"):
        monkeypatch.setattr(config, setting, str(data))
    monkeypatch.setattr(config, "DUCKDB_PATH", str(database))
    monkeypatch.setattr(config, "PRODUCT_LABELS_FILE", data / "product_labels.csv")
    monkeypatch.chdir(tmp_path)

    archive = backup(tmp_path / "out", datetime(2026, 1, 2, 3, 4, 5))

    assert archive.name == "carrefour-2026-01-02_030405.zip"
    assert zipfile.ZipFile(archive).namelist() == ["carrefour.duckdb", "data/receipt.json"]
    assert stat.S_IMODE(archive.stat().st_mode) == 0o600


def test_nothing_to_back_up_is_said(tmp_path, monkeypatch):
    for setting in ("RECEIPTS_SOURCE_DIR", "LOYALTY_SOURCE_DIR", "ORDERS_SOURCE_DIR"):
        monkeypatch.setattr(config, setting, str(tmp_path / "none"))
    monkeypatch.setattr(config, "DUCKDB_PATH", str(tmp_path / "none.duckdb"))
    monkeypatch.setattr(config, "PRODUCT_LABELS_FILE", tmp_path / "none.csv")
    with pytest.raises(SystemExit, match="Nothing to back up"):
        backup(tmp_path / "out")
    assert not (tmp_path / "out").exists()
