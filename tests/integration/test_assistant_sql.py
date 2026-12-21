"""The SQL written for the assistant must run: its examples, and the evaluation's answers."""

import importlib.util
import sys
from pathlib import Path

import pytest

pytest.importorskip("pydantic_ai")

from carrefour_receipts_api.assistant.grounding import EXAMPLE_QUERIES  # noqa: E402
from carrefour_receipts_api.assistant.sql_guard import validate_read_only_sql  # noqa: E402
from carrefour_receipts_api.db import connect_read_only  # noqa: E402

TOOL = Path(__file__).resolve().parents[2] / "tools" / "eval_assistant.py"


@pytest.fixture(scope="module")
def evaluation():
    spec = importlib.util.spec_from_file_location("eval_assistant", TOOL)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclasses look their module up there
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("question, sql", EXAMPLE_QUERIES)
def test_examples_shown_to_the_model_run(question, sql, demo_db):
    connection = connect_read_only(str(demo_db))
    connection.execute(validate_read_only_sql(sql))
    connection.close()


def test_every_reference_answer_exists(evaluation, demo_db):
    connection = connect_read_only(str(demo_db))
    for question, sql in evaluation.QUESTIONS:
        if isinstance(sql, str) and sql != evaluation.REFUSAL:
            expected = connection.execute(validate_read_only_sql(sql)).df()
            assert len(expected) and expected.notna().all(axis=None), question
    connection.close()
