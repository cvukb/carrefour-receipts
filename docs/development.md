# Development

## Setup

Tooling is [uv](https://docs.astral.sh/uv/). Python 3.13 (`.python-version`).

```bash
uv sync --extra all                      # = make install (dev + the full local stack)
cp .env.example .env
uv run pre-commit install                # wire the git hooks (lint/type on commit, tests on push)
```

> Add `--extra scraping` when you need browser extraction / the auth service: it is kept
> out of `all` because it is heavy (playwright).

> If a stray `VIRTUAL_ENV` (e.g. a conda env) is active, prefix uv commands with
> `env -u VIRTUAL_ENV` so uv uses the project venv.

### Extras

| Extra | Brings | Needed for |
| --- | --- | --- |
| `all` | `elt` + `analysis` + `dashboard` + `assistant` + `api` + `mcp` | the full local stack (one flag; what `make install` uses) |
| `elt` | dlt, duckdb, dbt-duckdb | the ELT + dbt pipeline |
| `analysis` | scikit-learn, scipy, matplotlib, seaborn | legacy helpers of the extractor (`utils.py`) |
| `dashboard` | streamlit, plotly, duckdb | the analytics dashboard |
| `api` | fastapi, uvicorn | the auth service (browser login → cookies) |
| `assistant` | pydantic-ai-slim, plotly, sqlglot | NL financial assistant page ([assistant.md](assistant.md)) |
| `mcp` | mcp, duckdb, sqlglot | MCP server ([assistant.md](assistant.md#from-claude-code-or-claude-desktop-mcp)) |
| `scraping` | playwright, patchright, curl_cffi | browser extraction + auth-service login (heavy — not in `all`) |

The granular extras keep the **Docker images** lean (`dashboard` or `elt` only); local
development and CI use `all`.

`structlog` ships in the core dependencies (structured logging).

## Make targets

| Target | Does |
| --- | --- |
| `make install` | sync the full local stack (`all`) |
| `make lint` / `make format` / `make format-check` / `make typecheck` | ruff check / ruff format (write) / ruff format (check only) / mypy on the modern stack |
| `make test` | offline tests with coverage (`-m "not integration"`), in parallel (pytest-xdist) |
| `make elt` | dlt-load receipts + loyalty into DuckDB |
| `make dbt` | `dbt build` (models + tests) |
| `make build` | `elt` then `dbt` — the full pipeline |
| `make classify` | ask the configured model to classify the product labels ([how](processing.md)) |
| `make refresh-cpi` / `make refresh-ciqual` | update the reference data: INSEE food prices / nutrients of the foods in `seed_foods.csv` |
| `make docs-dbt` | generate + serve the dbt documentation site |
| `make dashboard` | run the Streamlit dashboard |
| `make assistant` | dashboard + assistant page ([assistant.md](assistant.md)) |
| `make eval-assistant` | score the assistant on reference questions (uses your quota) |
| `make demo` | dashboard on a fictional 3-year dataset, in its own database |
| `make auth-service` | run the FastAPI auth service (browser login → cookies) |
| `make backup` | dated zip of the extractions, database and labels in `BACKUP_DIR`, without cookies or secrets. Restore by unzipping at the repository root (files outside it are stored under their full path) |
| `make audit` | known vulnerabilities in the locked dependencies ([below](#secrets-and-dependencies)) |
| `make docker-build` / `make docker-run` | build / run the dashboard container |
| `make clean` | remove the DuckDB file, dbt artifacts and the dlt pipeline state (full reset) |

## Pre-commit hooks

[.pre-commit-config.yaml](../.pre-commit-config.yaml) mirrors the CI. The hooks call
`uv run` directly, so they also work without `make`.

| Stage | Hooks |
| --- | --- |
| **commit** | gitleaks, ruff format and `ruff check --fix` (both rewrite files: stage again), mypy, large-file and merge-conflict guards |
| **push** | offline tests (`-m "not integration"`) |

```bash
uv run pre-commit install                 # one-time: wire commit + push hooks
uv run pre-commit run --all-files         # run the commit-stage hooks on demand
uv run pre-commit run --all-files --hook-stage pre-push   # also run the test hook
```

The push hook needs the full stack installed (`make install`).

## Secrets and dependencies

[.gitleaks.toml](../.gitleaks.toml) adds Carrefour card numbers to gitleaks' own rules. The
commit hook scans what is staged, CI scans the committed files. A new fictional card number
in a test has to be added to the allowlist there.

Dependabot ([dependabot.yml](../.github/dependabot.yml)) opens the update pull requests.
`make audit` lists the known vulnerabilities of the lock file at any time; it does not block
the CI, since a fix may not exist yet or be capped by another library.

## Loading your real data

The defaults point at committed fixtures. To load your own extracts, either edit `.env`
(`RECEIPTS_SOURCE_DIR`, `LOYALTY_SOURCE_DIR`) or pass flags (both take a directory of JSON):

```bash
uv run python -m carrefour_receipts_api.elt.load \
    --source data \
    --loyalty data \
    --orders data \
    --dataset raw
```

`--pipelines-dir <path>` points dlt's pipeline state at a chosen directory (default: dlt's own
location). Used by the containerized batch to keep state on a persistent volume — see
[deployment.md](deployment.md).

## Tests

`pytest` markers (see `pyproject.toml`): `fast`, and `integration` (hits the live API;
needs local cookies/secrets). CI runs `-m "not integration"`. `tests/conftest.py` builds
real databases (loader + dbt) on fictional data with known answers: see
`tests/integration/test_marts.py`. Coverage: `make test` reports it and fails below 75%
(`--cov-fail-under`, also in the push hook).

## CI

[.github/workflows/ci.yml](../.github/workflows/ci.yml) runs three jobs in parallel, none
touching the live API:

- **secrets** — gitleaks over the committed files.
- **static** — ruff, then mypy (its cache is kept between runs).
- **tests** — pytest with coverage (it builds every dbt model on fictional data), then
  `make build` on the fixtures, as in the README quickstart.

The uv version is written in `ci.yml` and in both Dockerfiles: change them together
(Dependabot only proposes the Dockerfiles).

## Environment variables

Loaded by [config.py](../src/carrefour_receipts_api/config.py) from `.env`. Full list and
defaults in [.env.example](../.env.example):

| Variable | Default | Purpose |
| --- | --- | --- |
| `DATA_DIRECTORY` | `data` | root for cookies/secrets/extracts |
| `COOKIES_FILE`, `SECRETS_FILE` | `data/cookies.txt`, `data/secrets.yml` | auth inputs |
| `LOYALTY_CARD_NUMBER`, `PASS_CARD_NUMBER` | _(empty)_ | fidélité card numbers (PII) — receipt/loyalty endpoint params. **Resolved env-var-first, then `SECRETS_FILE`** (the auth service scrapes/saves them there). |
| `CARREFOUR_CARDS_URL` | `…/loyalty/my-cards` | authenticated JSON endpoint the auth service reads for the card numbers |
| `CARREFOUR_TLS_IMPERSONATE` | `edge101` | curl_cffi browser TLS fingerprint (past Cloudflare) |
| `DUCKDB_PATH` | `carrefour.duckdb` | DuckDB file (also read by the dbt profile) |
| `DUCKDB_DATASET` | `raw` | dlt target schema |
| `DBT_SEND_ANONYMOUS_USAGE_STATS`, `RUNTIME__DLTHUB_TELEMETRY` | _(sent)_ | set both to `false` to keep dbt's and dlt's anonymous usage statistics off ([dbt](https://docs.getdbt.com/reference/global-configs/usage-stats), [dlt](https://dlthub.com/docs/reference/telemetry)) |
| `RECEIPTS_SOURCE_DIR`, `LOYALTY_SOURCE_DIR`, `ORDERS_SOURCE_DIR` | fixtures | ELT inputs (dirs of JSON) |
| `BACKUP_DIR` | `~/carrefour-backups` | where `make backup` writes |
| `PRODUCT_LABELS_FILE` | `data/product_labels.csv` | your label → subcategory decisions ([how](processing.md)) |
| `GIFT_VOUCHER_DISCOUNT_PERCENT` | `0` | discount at which you buy gift vouchers ([how](analysis.md#savings--mart_monthly_overview)) |
| `HOUSEHOLD_SIZE` | `1` | people fed by the purchases, for the per-person nutrition view ([how](nutrition.md)) |
| `ASSISTANT_MODEL` | `claude-agent:claude-opus-5-5` | assistant backend, `provider:model` ([assistant.md](assistant.md)) |
| `LOG_LEVEL`, `LOG_JSON` | `INFO`, `false` | logging level / JSON output |

## Conventions

- Secrets and PII live in `.env` and `data/` — both git-ignored. Never commit them.
- Mypy is gated on the modern surface (`STACK` in the [Makefile](../Makefile)); legacy
  modules carry typing debt.
