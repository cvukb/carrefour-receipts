"""Guarded, read-only SQL execution for the assistant.

Three independent barriers, because the SQL is written by a model and the same file
holds the loyalty card number (``raw.*`` / ``stg_*``):

1. :func:`validate_read_only_sql` - static analysis of the query (sqlglot);
2. the DuckDB connection is read-only and cannot reach files or the network;
3. the *physical plan* is inspected: whatever the SQL looks like, DuckDB's own planner
   says which tables it is about to scan.
"""

from __future__ import annotations

import json
import threading
from typing import Any

import duckdb
import pandas as pd

from carrefour_receipts_api.assistant.sql_guard import (
    UnsafeSqlError,
    is_allowed_table,
    validate_read_only_sql,
)
from carrefour_receipts_api.db import connect_read_only

# Hard cap on rows kept for the UI; the model itself only sees a short preview.
MAX_ROWS = 5000
TIMEOUT_SECONDS = 30


class ReadOnlyRunner:
    """Runs guarded queries and remembers each ``(sql, dataframe)`` for display."""

    def __init__(self, database_path: str | None = None) -> None:
        self._database_path = database_path
        self.executed: list[tuple[str, pd.DataFrame]] = []

    def run_sql(self, sql: str) -> pd.DataFrame:
        """Execute one analytical query; raises ``UnsafeSqlError`` or ``duckdb.Error``."""
        sql = sql.strip().rstrip(";")
        validate_read_only_sql(sql)
        con = connect_read_only(self._database_path)
        watchdog = threading.Timer(TIMEOUT_SECONDS, con.interrupt)
        watchdog.start()
        try:
            _check_scanned_tables(con, sql)
            relation = con.execute(sql)
            columns = [c[0] for c in relation.description or []]
            df = pd.DataFrame(relation.fetchmany(MAX_ROWS), columns=columns)
        finally:
            watchdog.cancel()
            con.close()
        self.executed.append((sql, df))
        return df


def _check_scanned_tables(con: duckdb.DuckDBPyConnection, sql: str) -> None:
    row = con.execute(f"explain (format json) {sql}").fetchone()
    for node in json.loads(row[1]) if row else []:
        for table in _scanned_tables(node):
            parts = table.replace('"', "").lower().split(".")
            schema = parts[-2] if len(parts) > 1 else None
            if not is_allowed_table(schema, parts[-1]):
                raise UnsafeSqlError(f"Table non autorisée dans le plan d'exécution : '{table}'.")


def _scanned_tables(node: dict[str, Any]) -> list[str]:
    extra = node.get("extra_info") or {}
    tables = [str(extra["Table"])] if isinstance(extra, dict) and extra.get("Table") else []
    for child in node.get("children") or []:
        tables += _scanned_tables(child)
    return tables
