"""The MCP server, called as a client would: in memory, then as a real process."""

from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

import pytest

pytest.importorskip("mcp.server.mcpserver")

import duckdb  # noqa: E402
from mcp.client import Client  # noqa: E402
from mcp.client.stdio import StdioServerParameters, stdio_client  # noqa: E402

from carrefour_receipts_api.assistant.mcp_server import build_server  # noqa: E402


@pytest.fixture
def db(tmp_path: Path) -> Path:
    path = tmp_path / "t.duckdb"
    with duckdb.connect(str(path)) as con:
        con.execute("create table fct_receipts as select range as total_paid from range(300)")
        con.execute("create table int_purchases as select timestamp '2025-01-02' purchase_date")
        con.execute("create table stg_receipts as select 'SECRET-CARD' as loyalty_card_number")
    return path


def _call(target, tool: str, **arguments) -> tuple[bool, str]:
    async def run():
        async with Client(target) as client:
            result = await client.call_tool(tool, arguments)
            return bool(result.is_error), result.content[0].text

    return asyncio.run(run())


def test_exposes_two_read_only_tools(db: Path) -> None:
    async def tools():
        async with Client(build_server(str(db))) as client:
            return (await client.list_tools()).tools

    listed = asyncio.run(tools())
    assert {t.name for t in listed} == {"describe_data", "run_sql"}
    assert all(t.annotations.read_only_hint for t in listed)


def test_describes_the_data_without_the_private_tables(db: Path) -> None:
    failed, text = _call(build_server(str(db)), "describe_data")
    assert not failed
    assert "main.fct_receipts" in text
    assert "loyalty_card_number" not in text
    assert "make_chart" not in text  # a dashboard tool this server does not have


def test_runs_a_query_and_says_when_rows_are_cut(db: Path) -> None:
    server = build_server(str(db))
    assert _call(server, "run_sql", sql="select sum(total_paid) s from fct_receipts") == (
        False,
        "Lignes : 1\ns\n44850\n",
    )
    failed, text = _call(server, "run_sql", sql="select * from fct_receipts")
    assert not failed
    assert text.startswith("Lignes : 300 (200 premières affichées)\n")
    assert len(text.splitlines()) == 202


@pytest.mark.parametrize(
    "sql",
    [
        "select * from stg_receipts",
        "with fct_x as (select * from main.stg_receipts) select * from fct_x",
        "drop table fct_receipts",
        "select * from read_csv('/etc/passwd')",
        "select nope from fct_receipts",
    ],
)
def test_refusals_reach_the_client_as_errors(db: Path, sql: str) -> None:
    failed, text = _call(build_server(str(db)), "run_sql", sql=sql)
    assert failed
    assert "corrige-la" in text
    assert "SECRET-CARD" not in text


def test_missing_database_is_explained(tmp_path: Path) -> None:
    server = build_server(str(tmp_path / "absent.duckdb"))
    for tool, arguments in (("describe_data", {}), ("run_sql", {"sql": "select 1"})):
        failed, text = _call(server, tool, **arguments)
        assert failed and "make build" in text


def test_database_is_free_between_calls(db: Path) -> None:
    server = build_server(str(db))
    _call(server, "describe_data")
    _call(server, "run_sql", sql="select 1 as x from fct_receipts limit 1")
    with duckdb.connect(str(db)) as con:  # a writer, as `make build`
        con.execute("create table t (x int)")


def test_real_process_over_stdio(db: Path) -> None:
    parameters = StdioServerParameters(
        command=sys.executable,
        args=["-m", "carrefour_receipts_api.assistant.mcp_server"],
        env={**os.environ, "DUCKDB_PATH": str(db)},
    )
    failed, text = _call(
        stdio_client(parameters), "run_sql", sql="select count(*) n from fct_receipts"
    )
    assert (failed, text) == (False, "Lignes : 1\nn\n300\n")
