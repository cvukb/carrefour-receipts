"""Numbers typed by hand in ``.env``."""

import pytest

from carrefour_receipts_api.config import _number


@pytest.mark.parametrize(
    ("text", "value"), [("5", 5.0), ("2,5", 2.5), ("", 1.0)], ids=["integer", "comma", "empty"]
)
def test_number_reads_what_people_type(text, value, monkeypatch):
    monkeypatch.setenv("SOME_RATE", text)
    assert _number("SOME_RATE", 1, low=0, high=99) == value


@pytest.mark.parametrize("text", ["5%", "cinq", "nan", "-1", "100"])
def test_a_typo_is_refused_not_guessed(text, monkeypatch):
    monkeypatch.setenv("SOME_RATE", text)
    with pytest.raises(ValueError, match="SOME_RATE"):
        _number("SOME_RATE", 1, low=0, high=99)
