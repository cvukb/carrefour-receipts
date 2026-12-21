"""Unit tests for the auth-service account (loyalty/Pass card) endpoints."""

import pytest

pytestmark = pytest.mark.fast

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from carrefour_receipts_api import config  # noqa: E402
from carrefour_receipts_api.auth_service.app import app  # noqa: E402
from carrefour_receipts_api.secrets_store import read_secrets  # noqa: E402


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "SECRETS_FILE", str(tmp_path / "secrets.yml"))
    monkeypatch.delenv("LOYALTY_CARD_NUMBER", raising=False)
    monkeypatch.delenv("PASS_CARD_NUMBER", raising=False)
    return TestClient(app)


def test_post_account_writes_secrets(client):
    resp = client.post(
        "/account",
        data={"loyalty_card_number": "64070450001234", "pass_card_number": "9999990000007654321"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["ok"] is True
    assert body["loyalty_present"] is True and body["pass_present"] is True
    assert read_secrets(config.SECRETS_FILE) == {
        "loyaltyCardNumber": "64070450001234",
        "passCardNumber": "9999990000007654321",
    }


def test_post_account_partial_does_not_wipe(client):
    client.post("/account", data={"loyalty_card_number": "111", "pass_card_number": "222"})
    client.post("/account", data={"loyalty_card_number": "999", "pass_card_number": ""})
    assert read_secrets(config.SECRETS_FILE) == {
        "loyaltyCardNumber": "999",
        "passCardNumber": "222",
    }


def test_index_shows_loyalty_card(client):
    client.post("/account", data={"loyalty_card_number": "64070450001234"})
    html = client.get("/").text
    assert "Loyalty / fidélité card" in html
    assert "64070450001234" in html


@pytest.fixture
def my_cards(monkeypatch, tmp_path):
    """``my_cards(status, text)`` makes the my-cards endpoint answer that; returns cookies."""
    import sys
    from types import ModuleType, SimpleNamespace

    from carrefour_receipts_api.auth_service.cookies import (
        cookie_header_to_netscape,
        write_cookies_file,
    )

    cookies = str(tmp_path / "cookies.txt")
    write_cookies_file(cookie_header_to_netscape("cookie: session=abc"), cookies)

    def answer(status: int, text: str) -> str:
        def get(url, *, cookies, **kwargs):
            assert cookies == {"session": "abc"}
            return SimpleNamespace(status_code=status, text=text)

        fake = ModuleType("curl_cffi")
        fake.requests = SimpleNamespace(get=get)
        monkeypatch.setitem(sys.modules, "curl_cffi", fake)
        return cookies

    return answer


def test_card_numbers_are_saved_after_login(client, my_cards):
    from carrefour_receipts_api.auth_service.browser import _save_card_numbers

    _save_card_numbers(
        my_cards(
            200,
            '{"attributes": [{"loyaltyCardNumber": "0000001234567", "loyaltyCardType": "LOYALTY"}]}',
        )
    )
    assert read_secrets(config.SECRETS_FILE) == {"loyaltyCardNumber": "9135720000001234567"}


@pytest.mark.parametrize("status, text", [(403, "<html>"), (200, "<html>"), (200, "{}")])
def test_failed_card_capture_neither_raises_nor_writes(client, my_cards, status, text):
    from pathlib import Path

    from carrefour_receipts_api.auth_service.browser import _save_card_numbers

    _save_card_numbers(my_cards(status, text))
    assert not Path(config.SECRETS_FILE).exists()


@pytest.mark.parametrize("captured", [True, False])
def test_success_page_says_what_was_really_captured(client, monkeypatch, captured):
    from carrefour_receipts_api.auth_service import browser

    async def login() -> int:
        if captured:
            browser.write_secrets(config.SECRETS_FILE, loyaltyCardNumber="9135720000001234567")
        return 3

    monkeypatch.setattr(browser, "capture_cookies_via_browser", login)
    html = client.post("/login/browser").text
    assert ("run the extractor" in html) is captured
    assert ("Enter your loyalty number" in html) is not captured
