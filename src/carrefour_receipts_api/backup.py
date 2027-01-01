"""Dated copy of what cannot be downloaded again: extractions, database, your labels.

Cookies, secrets and the browser profile are never copied.
"""

from __future__ import annotations

import os
import zipfile
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path

from carrefour_receipts_api import config
from carrefour_receipts_api.db import connect_read_only

# Folders of the data directory that hold nothing of yours to keep.
_SKIPPED = {"browser_profile", "demo", ".dlt"}


def _files() -> Iterator[Path]:
    """Every file worth keeping, each one once."""
    found: set[Path] = set()
    sources = (config.RECEIPTS_SOURCE_DIR, config.LOYALTY_SOURCE_DIR, config.ORDERS_SOURCE_DIR)
    for source in map(Path, sources):
        for file in source.rglob("*.json"):
            if not _SKIPPED.intersection(file.relative_to(source).parts):
                found.add(file.resolve())
    database = Path(config.DUCKDB_PATH)
    for file in (database, Path(f"{database}.wal"), config.PRODUCT_LABELS_FILE):
        if file.is_file():
            found.add(file.resolve())
    yield from sorted(found)


def backup(destination: Path, now: datetime | None = None) -> Path:
    """Write the archive into ``destination`` and return its path."""
    files = list(_files())
    if not files:
        raise SystemExit("Nothing to back up: no database and no extraction found.")
    destination.mkdir(parents=True, exist_ok=True)
    archive = destination / f"carrefour-{now or datetime.now():%Y-%m-%d_%H%M%S}.zip"
    # Holding a read connection keeps a load from writing the database while it is copied.
    database = Path(config.DUCKDB_PATH)
    lock = connect_read_only(str(database)) if database.is_file() else None
    try:
        # Personal data: readable by you only, from the first byte.
        with os.fdopen(os.open(archive, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as out:
            with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zipped:
                for file in files:
                    zipped.write(file, _name(file))
    finally:
        if lock is not None:
            lock.close()
    return archive


def _name(file: Path) -> str:
    """Path inside the archive: as seen from the current folder when it is below it."""
    here = Path.cwd().resolve()
    return str(file.relative_to(here) if file.is_relative_to(here) else file.relative_to("/"))


if __name__ == "__main__":
    print(backup(Path(config.BACKUP_DIR).expanduser()))
