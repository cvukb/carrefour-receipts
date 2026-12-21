"""The one way the app opens DuckDB for reading.

DuckDB refuses two simultaneous connections to a file *within a process* when their
configurations differ, and the dashboard and the assistant share a Streamlit process.
Everything that reads therefore goes through here.
"""

from __future__ import annotations

import duckdb

from carrefour_receipts_api import config


def connect_read_only(db_path: str | None = None) -> duckdb.DuckDBPyConnection:
    """Open the database read-only, with no filesystem/network access from SQL."""
    return duckdb.connect(
        db_path or config.DUCKDB_PATH,
        read_only=True,
        config={"enable_external_access": "false", "lock_configuration": "true"},
    )
