"""The dashboard says when the extraction is getting old."""

from datetime import date

import pytest

pytest.importorskip("streamlit")

from carrefour_receipts_api.dashboard.components import stale_warning  # noqa: E402


def test_recent_purchases_need_no_warning():
    assert stale_warning(date(2026, 1, 1), date(2026, 2, 15)) is None


def test_old_purchases_are_flagged_with_their_age():
    assert "46 jours" in (stale_warning(date(2026, 1, 1), date(2026, 2, 16)) or "")
