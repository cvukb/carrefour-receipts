"""The assistant end to end without network: scripted model, real tools, real DuckDB."""

import stat
import sys
from pathlib import Path

import pytest

pytest.importorskip("pydantic_ai")  # skipped when the `assistant` extra isn't installed

import duckdb  # noqa: E402
import pandas as pd  # noqa: E402
from pydantic_ai import ModelResponse, TextPart, ToolCallPart  # noqa: E402
from pydantic_ai.models.function import FunctionModel  # noqa: E402

from carrefour_receipts_api import config  # noqa: E402
from carrefour_receipts_api.assistant import read_only_runner  # noqa: E402
from carrefour_receipts_api.assistant.agent import (  # noqa: E402
    answer,
    billing_mode,
    build_agent,
)
from carrefour_receipts_api.assistant.charts import build_chart  # noqa: E402
from carrefour_receipts_api.assistant.read_only_runner import ReadOnlyRunner  # noqa: E402
from carrefour_receipts_api.assistant.sql_guard import UnsafeSqlError  # noqa: E402

pytestmark = pytest.mark.fast


@pytest.fixture
def db(tmp_path: Path) -> str:
    path = str(tmp_path / "t.duckdb")
    con = duckdb.connect(path)
    con.execute("create schema raw; create table raw.receipts as select 'CARD' as card")
    con.execute("create view stg_receipts as select * from raw.receipts")
    con.execute("create table int_purchases as select timestamp '2024-02-10' as purchase_date")
    con.execute("create table mart_monthly_spend as select * from "
                "(values ('2024-01', 10.5), ('2024-02', 20.0)) t(year_month, total_paid)")  # fmt: skip
    con.close()
    return path


def _scripted(*steps):
    """A model that plays ``steps`` in order and records what it was sent."""
    seen: list = []

    def play(messages, info):
        seen.append(messages)
        step = steps[len(seen) - 1]
        part = TextPart(step) if isinstance(step, str) else ToolCallPart(*step)
        return ModelResponse(parts=[part])

    return FunctionModel(play), seen


def test_answer_recovers_from_bad_sql_and_charts(db):
    sql = "select year_month, total_paid from main.mart_monthly_spend order by 1"
    chart = {
        "result_number": 1,
        "kind": "bar",
        "x": "year_month",
        "y": ["total_paid"],
        "title": "T",
    }
    model, seen = _scripted(
        ("run_sql", {"sql": "select nope from main.mart_monthly_spend"}),
        ("run_sql", {"sql": "select * from stg_receipts"}),
        ("run_sql", {"sql": sql}),
        ("make_chart", {**chart, "y": ["absent"]}),
        ("make_chart", chart),
        "Voilà.",
    )
    reply = answer(build_agent(model, db), "Par mois ?", db_path=db)

    assert reply.text == "Voilà."
    assert [q for q, _ in reply.sql_results] == [sql]  # refused queries never executed
    assert list(reply.charts[0].data[0].y) == [10.5, 20.0]
    assert "nope" in str(seen[1][-1])  # the DuckDB error reached the model
    assert "CARD" not in str(seen)


def test_history_is_carried_to_the_next_question(db):
    model, seen = _scripted("Un.", "Deux.")
    agent = build_agent(model, db)
    first = answer(agent, "Première ?", db_path=db)
    answer(agent, "Seconde ?", first.messages, db)
    assert "Première ?" in str(seen[1]) and "Un." in str(seen[1])


def test_plan_check_blocks_forbidden_tables_even_without_static_guard(db, monkeypatch):
    monkeypatch.setattr(read_only_runner, "validate_read_only_sql", lambda sql: sql)
    runner = ReadOnlyRunner(db)
    for sql in ("select * from stg_receipts", "select * from raw.receipts"):
        with pytest.raises(UnsafeSqlError):
            runner.run_sql(sql)
    with pytest.raises(duckdb.Error):  # no filesystem, even past the guard
        runner.run_sql("select * from read_text('/etc/hosts')")
    assert runner.executed == []


def test_chart_rejects_what_cannot_be_plotted():
    df = pd.DataFrame({"m": ["a", "b"], "v": [1, 2], "s": ["x", None]})
    assert len(build_chart(df, "line", "m", ["v"], "t", color="s").data) == 2
    for bad in ({"y": ["zz"]}, {"y": []}, {"y": ["m"]}):
        with pytest.raises(ValueError):
            build_chart(df, "bar", "m", title="t", **bad)


def test_subscription_mode_never_receives_api_credentials(db, tmp_path, monkeypatch):
    """A key in the environment would silently bill the API instead of the plan."""
    from pydantic_ai.models.claude_agent import ClaudeAgentModel
    from pydantic_ai.providers.claude_agent import ClaudeAgentProvider

    dump = tmp_path / "env.txt"
    fake = tmp_path / "claude"
    fake.write_text(
        f"#!{sys.executable}\nimport os\n"
        f"open({str(dump)!r}, 'a').write(repr(dict(os.environ)) + '\\n')\nraise SystemExit(1)\n"
    )
    fake.chmod(fake.stat().st_mode | stat.S_IXUSR)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-secret")
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "tok-secret")
    model = ClaudeAgentModel("claude-opus-5-5", provider=ClaudeAgentProvider(cli_path=fake))
    with pytest.raises(Exception):  # noqa: B017 - the fake executable always fails
        answer(build_agent(model, db), "?", db_path=db)
    assert dump.exists()
    received = dump.read_text()
    assert "sk-secret" not in received and "tok-secret" not in received


@pytest.mark.parametrize(
    ("model", "env", "expected"),
    [
        ("claude-agent:claude-opus-5-5", {}, None),
        ("anthropic:claude-opus-5-5", {}, "ANTHROPIC_API_KEY"),
        ("anthropic:claude-opus-5-5", {"ANTHROPIC_API_KEY": "k"}, None),
        ("ollama:qwen3", {}, "OLLAMA_BASE_URL"),
        ("gpt-4o-mini", {"ASSISTANT_LLM_API_KEY": "k"}, "ne sont plus lues"),
    ],
)
def test_configuration_problems_are_explained(model, env, expected, monkeypatch):
    for name in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "OLLAMA_BASE_URL", "ASSISTANT_LLM_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setattr(config, "ASSISTANT_MODEL", model)
    problem = config.assistant_problem()
    assert problem is None if expected is None else expected in (problem or "")


def test_billing_mode_names_who_pays():
    assert billing_mode("claude-agent:x") == "abonnement Claude"
    assert billing_mode("openai:x") == "API"
    assert billing_mode("ollama:x") == "local"
