"""The browser login is recognised by address prefixes, without any browser."""

import asyncio
from types import SimpleNamespace

import pytest

from carrefour_receipts_api.auth_service import browser

pytestmark = pytest.mark.fast

ACCOUNT = "https://www.carrefour.fr/mon-compte"
HOME = "https://www.carrefour.fr/"
SSO = "https://moncompte.carrefour.fr/iam/XUI/#login/&goto=abc"
CALLBACK = "https://www.carrefour.fr/login/check?code=abc"


class _Browsing:
    """A browser context whose only tab shows the next address at each look."""

    def __init__(self, *urls):
        self.urls, self.looks = list(urls), 0

    @property
    def pages(self):
        url = self.urls[min(self.looks, len(self.urls) - 1)]
        self.looks += 1
        return [SimpleNamespace(url=url)]


def _wait(browsing, timeout_s=0.05):
    asyncio.run(browser._wait_for_login(browsing, ACCOUNT, timeout_s, poll_s=0.001))


def test_coming_back_from_the_sso_is_a_login():
    browsing = _Browsing(HOME, SSO, SSO, CALLBACK, HOME)
    _wait(browsing)
    assert browsing.looks == 5  # not on the home page first, nor on the callback


def test_browsing_the_shop_is_not_a_login():
    with pytest.raises(TimeoutError):
        _wait(_Browsing(HOME, HOME + "drive"))


def test_staying_on_the_account_page_means_already_signed_in(monkeypatch):
    monkeypatch.setattr(browser, "_ALREADY_SIGNED_IN_S", 0.01)  # ten real seconds otherwise
    _wait(_Browsing(ACCOUNT), timeout_s=20)
