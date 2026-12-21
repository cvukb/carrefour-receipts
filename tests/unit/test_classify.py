"""`make classify` without network: scripted model, real prompt and validation."""

import json

import pytest

pytest.importorskip("pydantic_ai")  # skipped when the `assistant` extra isn't installed

from pydantic_ai import ModelResponse, ToolCallPart  # noqa: E402
from pydantic_ai.models.function import FunctionModel  # noqa: E402

from carrefour_receipts_api.assistant.classify import classify_labels  # noqa: E402

pytestmark = pytest.mark.fast

SUBCATEGORIES = {"fruit": "Fruits", "paper": "Papier"}
LABELS = [("BANANE", "5.5"), ("RLX", "20.0"), ("???", None)]


def _answers(*pairs):
    return [{"number": number, "subcategory": name} for number, name in pairs]


def _model(*replies):
    seen = []

    def play(messages, info):
        seen.append(messages)
        tool = info.output_tools[0].name
        return ModelResponse(parts=[ToolCallPart(tool, {"response": replies[len(seen) - 1]})])

    return FunctionModel(play), seen


def test_returns_a_decision_per_label_and_admits_ignorance():
    model, _ = _model(_answers((1, "fruit"), (2, "paper"), (3, "unknown")))
    assert classify_labels(LABELS, SUBCATEGORIES, model) == {
        "BANANE": "fruit",
        "RLX": "paper",
        "???": "",
    }


def test_invented_or_missing_answers_are_sent_back():
    model, seen = _model(
        _answers((1, "banana-ish"), (2, "paper")),
        _answers((1, "fruit"), (2, "paper"), (3, "unknown")),
    )
    assert classify_labels(LABELS, SUBCATEGORIES, model)["BANANE"] == "fruit"
    assert len(seen) == 2
    correction = json.dumps(str(seen[1]))
    assert "banana-ish" in correction and "[3]" in correction


def test_only_labels_and_vat_rates_are_sent():
    model, seen = _model(_answers((1, "fruit"), (2, "paper"), (3, "unknown")))
    classify_labels(LABELS, SUBCATEGORIES, model)
    prompt = seen[0][0].parts[-1].content
    assert prompt == "1. BANANE (TVA 5.5 %)\n2. RLX (TVA 20.0 %)\n3. ???"
