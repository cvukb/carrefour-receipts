"""Central configuration, loaded from environment variables (and a local .env).

Importing this module calls ``load_dotenv`` once, so any entry point that needs
configuration just imports the constants below. Keeping paths, connection
strings and the DuckDB location here (instead of hard-coded literals scattered
across modules) is the security/ops fix flagged in the audit: secrets and
environment-specific values live in ``.env`` (git-ignored), not in the code.

See ``.env.example`` for the full list of supported variables.
"""

from __future__ import annotations

import math
import os
from pathlib import Path

from dotenv import find_dotenv, load_dotenv

from carrefour_receipts_api.secrets_store import read_secrets

# Walk up from the current working directory to find a .env (no error if absent).
load_dotenv(find_dotenv(usecwd=True))


def _get(name: str, default: str) -> str:
    return os.getenv(name, default)


def _number(name: str, default: float, *, low: float, high: float) -> float:
    """Numeric variable; a typo stops here instead of ending up in the figures."""
    text = os.getenv(name) or str(default)
    try:
        value = float(text.replace(",", "."))
    except ValueError:
        value = math.nan
    if not low <= value <= high:
        raise ValueError(f"{name}={text!r} in .env: expected a number from {low:g} to {high:g}")
    return value


# --- Filesystem / extraction ------------------------------------------------
DATA_DIRECTORY: str = _get("DATA_DIRECTORY", "data")
COOKIES_FILE: str = _get("COOKIES_FILE", f"{DATA_DIRECTORY}/cookies.txt")
SECRETS_FILE: str = _get("SECRETS_FILE", f"{DATA_DIRECTORY}/secrets.yml")

# --- Loyalty / fidélité identifiers (PII — keep out of git, never commit) ----
# Carrefour card numbers used as query params on the receipt/loyalty endpoints.
# Resolution: the environment variable wins (override), else the value captured by
# the auth service into SECRETS_FILE (data/secrets.yml), else empty. The auth
# service scrapes these from the account page or takes them from a manual form.
_secrets = read_secrets(SECRETS_FILE)
LOYALTY_CARD_NUMBER: str = os.getenv("LOYALTY_CARD_NUMBER") or _secrets.get("loyaltyCardNumber", "")
PASS_CARD_NUMBER: str = os.getenv("PASS_CARD_NUMBER") or _secrets.get("passCardNumber", "")

# --- Carrefour auth portal (used by the FastAPI auth service) ---------------
# Where to send the user to authenticate, and the account area we expect after a
# successful login (used to detect completion and harvest the session cookies).
CARREFOUR_LOGIN_URL: str = _get("CARREFOUR_LOGIN_URL", "https://www.carrefour.fr/")
CARREFOUR_ACCOUNT_URL: str = _get("CARREFOUR_ACCOUNT_URL", "https://www.carrefour.fr/mon-compte")
# Authenticated JSON endpoint listing the account's loyalty / Pass cards (each with its
# loyaltyCardNumber + loyaltyCardType); queried after login to capture them.
CARREFOUR_CARDS_URL: str = _get(
    "CARREFOUR_CARDS_URL", "https://www.carrefour.fr/api/user/secured/loyalty/my-cards"
)

# Persistent browser profile for the Playwright login flow. Reusing a real profile
# (history, prior Turnstile passes) makes the browser look like a returning user, so
# Cloudflare Turnstile is far less likely to challenge. Lives under data/ (git-ignored).
BROWSER_PROFILE_DIR: str = _get("BROWSER_PROFILE_DIR", f"{DATA_DIRECTORY}/browser_profile")

# Which real browser Playwright should drive (real-browser fingerprints clear Turnstile
# far better than bundled Chromium). Empty = auto: try Chrome, then Edge, then Chromium.
# Set to a Playwright channel ("chrome", "msedge", ...) to force one.
BROWSER_CHANNEL: str = _get("BROWSER_CHANNEL", "")

# TLS fingerprint the extractor's HTTP client (curl_cffi) impersonates. Cloudflare binds
# the cf_clearance cookie to the JA3 of the browser that solved the challenge, so plain
# curl/requests/httpx (OpenSSL) get a 403; curl_cffi reproduces a real browser handshake.
# Must match the browser family used for the auth-service login (default Edge).
CARREFOUR_TLS_IMPERSONATE: str = _get("CARREFOUR_TLS_IMPERSONATE", "edge101")

# --- Modern data stack (dlt -> DuckDB -> dbt) -------------------------------
DUCKDB_PATH: str = _get("DUCKDB_PATH", "carrefour.duckdb")
DUCKDB_DATASET: str = _get("DUCKDB_DATASET", "raw")
RECEIPTS_SOURCE_DIR: str = _get("RECEIPTS_SOURCE_DIR", "tests/fixtures/receipts")
LOYALTY_SOURCE_DIR: str = _get("LOYALTY_SOURCE_DIR", "tests/fixtures/loyalty")
ORDERS_SOURCE_DIR: str = _get("ORDERS_SOURCE_DIR", "tests/fixtures/orders")

# `make backup` writes there: outside the repository.
BACKUP_DIR: str = _get("BACKUP_DIR", "~/carrefour-backups")

# --- Product classification (dbt Python model dim_products) -------------------
# Your own label -> subcategory decisions, written by `make classify` and meant to be
# corrected by hand. They win over the generic keywords. Contains your real purchases:
# keep it out of git. Relative paths start from the folder of `.env`, not from wherever
# dbt happens to run.
_env_file = find_dotenv(usecwd=True)
PRODUCT_LABELS_FILE: Path = (Path(_env_file).parent if _env_file else Path.cwd()) / _get(
    "PRODUCT_LABELS_FILE", f"{DATA_DIRECTORY}/product_labels.csv"
)

# --- What the receipts do not say (dbt model dim_settings) ---------------------
# Gift vouchers bought below their face value (works council, insurer...): 5 = 100 EUR of
# vouchers paid 95. The till only shows the face value, so the saving is declared here.
GIFT_VOUCHER_DISCOUNT_PERCENT: float = _number("GIFT_VOUCHER_DISCOUNT_PERCENT", 0, low=0, high=99)
# People fed by these purchases, for the nutrition figures per person. 1.5 is accepted.
HOUSEHOLD_SIZE: float = _number("HOUSEHOLD_SIZE", 1, low=0.5, high=20)

# --- Assistant (Pydantic AI text-to-SQL over the DuckDB marts) ---------------
# "provider:model". The provider decides who pays:
#   claude-agent:  your own Claude subscription, through your logged-in Claude Code
#   anthropic: / openai:  paid API (ANTHROPIC_API_KEY / OPENAI_API_KEY)
#   ollama:        local model (OLLAMA_BASE_URL), nothing leaves the machine
ASSISTANT_MODEL: str = _get("ASSISTANT_MODEL", "claude-agent:claude-opus-5-5")
ASSISTANT_PROVIDERS: dict[str, str | None] = {  # provider -> required variable
    "claude-agent": None,
    "anthropic": "ANTHROPIC_API_KEY",
    "openai": "OPENAI_API_KEY",
    "ollama": "OLLAMA_BASE_URL",
}


def assistant_problem() -> str | None:
    """What is wrong with the assistant configuration, in French, or ``None`` if fine."""
    provider, _, model = ASSISTANT_MODEL.partition(":")
    if provider not in ASSISTANT_PROVIDERS or not model:
        known = ", ".join(f"`{p}:`" for p in ASSISTANT_PROVIDERS)
        legacy = (
            " Les variables `ASSISTANT_LLM_BASE_URL` et `ASSISTANT_LLM_API_KEY` de l'ancienne "
            "version ne sont plus lues."
            if os.getenv("ASSISTANT_LLM_BASE_URL") or os.getenv("ASSISTANT_LLM_API_KEY")
            else ""
        )
        return (
            f"`ASSISTANT_MODEL={ASSISTANT_MODEL}` doit être de la forme `fournisseur:modèle`, "
            f"avec un fournisseur parmi {known}.{legacy}"
        )
    required = ASSISTANT_PROVIDERS[provider]
    if required and not os.getenv(required):
        return f"`{required}` est absente de `.env`, or `{provider}:` en a besoin."
    return None
