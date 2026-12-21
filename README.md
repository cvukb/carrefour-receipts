<h1 align="center">Carrefour receipts analyzer</h1>

<p align="center">
<strong>Personal grocery analytics.</strong><br>
dlt → DuckDB → dbt pipeline · Streamlit dashboard · natural-language SQL assistant.
</p>

<p align="center">
<a href="https://github.com/ChristopheVuong/carrefour_receipts/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/ChristopheVuong/carrefour_receipts/actions/workflows/ci.yml/badge.svg"></a>
<a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-blue.svg"></a>
<img alt="Python 3.13" src="https://img.shields.io/badge/python-3.13-aff.svg">
<img alt="Linux, Win, Mac" src="https://img.shields.io/badge/os-linux%2C%20win%2C%20mac-pink.svg">
</p>

<br>

## What it does

End-to-end personal grocery analytics — from browser login to conversational insights.

**🔐 Browser authentication** — a real Chrome/Edge window opens, you sign in (Cloudflare Turnstile included), and the session cookies and the loyalty and Pass card numbers are saved locally.

**📥 Extraction pipeline** — pulls in-store receipts, Drive orders and fidélité operations from the authenticated API, loads them into DuckDB via dlt, and transforms them into analytics-ready marts with dbt.

**📊 Dashboard + NL assistant** — a Streamlit dashboard (spending, personal inflation, real savings, forecast, nutrition) paired with a conversational assistant: ask in French, get read-only SQL, a result table and a Plotly chart — runs on your Claude subscription, a paid API (Anthropic, OpenAI) or a local Ollama model.

**🔌 MCP server** — ask about your groceries from Claude Code or Claude Desktop, read-only ([setup](docs/assistant.md#from-claude-code-or-claude-desktop-mcp)).

## Prerequisites

| Tool | Version | Install |
| --- | --- | --- |
| [uv](https://docs.astral.sh/uv/) | ≥ 0.5 | `curl -LsSf https://astral.sh/uv/install.sh \| sh` (Linux/Mac) · `winget install astral-sh.uv` (Windows) |
| Python | 3.13 | `uv python install 3.13` — managed automatically by uv, no system Python needed |
| GNU Make | any | pre-installed on Linux/Mac · `winget install GnuWin32.Make` on Windows |
| Chrome or Edge | latest | required by the Playwright auth service for live data extraction (not needed for the fixture-based quickstart) |

## Quickstart

The quickstart uses bundled test fixtures — no Carrefour account required.

```bash
make install                           # install dependencies
cp .env.example .env                   # configure paths and keys (.env is git-ignored)
make build                             # load fixtures into DuckDB + dbt build + tests
make dashboard                         # analytics dashboard  →  http://localhost:8501
make assistant                         # dashboard + NL assistant (Claude subscription by default)
make demo                              # same, on three fictional years: more to see than the fixtures
```

### Live data extraction (Carrefour account required)

```bash
uv sync --extra all --extra scraping
make auth-service   # http://localhost:8000, then sign in in the Chrome/Edge window
uv run python -m carrefour_receipts_api.user_api_extractor --type receipt
uv run python -m carrefour_receipts_api.user_api_extractor --type loyalty_operation
uv run python -m carrefour_receipts_api.user_api_extractor --type order   # Drive
# in .env: RECEIPTS_SOURCE_DIR=data, LOYALTY_SOURCE_DIR=data, ORDERS_SOURCE_DIR=data
make clean          # only once, if you ran the quickstart: drops the fixture rows
make build          # load the JSON into DuckDB + rebuild the dbt models
```

> `make elt` only *loads* files already on disk; the extractor is what calls Carrefour.
> Do not run `make clean` once real history has accumulated: loyalty older than a few
> months cannot be fetched again (rebuild only from archived extracts).

> The browser login uses Playwright with a persistent profile to pass Cloudflare Turnstile.
> Set `BROWSER_CHANNEL=chrome` (or `msedge`) in `.env` to force a specific browser.

## Documentation

This README is intentionally a short index. Detailed docs live in two **independent**
places:

### Codebase (`docs/`)

| Page | What it covers |
| --- | --- |
| [docs/usage.md](docs/usage.md) | **Start here** — full walkthrough: auth → extract → build → dashboard → refresh |
| [docs/architecture.md](docs/architecture.md) | End-to-end data flow and how the pieces fit |
| [docs/api-extraction.md](docs/api-extraction.md) | Scraping & authentication (cookies, Cloudflare), extractors |
| [docs/processing.md](docs/processing.md) | Product classification, loading rules, loyalty coverage, reconciliation |
| [docs/analysis.md](docs/analysis.md) | Inflation, spending breakdown, forecast: methods and limits |
| [docs/nutrition.md](docs/nutrition.md) | Servings and nutrients: sources, conventions, limits |
| [docs/dashboard.md](docs/dashboard.md) | Running the Streamlit dashboard (local + Docker) |
| [docs/assistant.md](docs/assistant.md) | Natural-language SQL assistant (subscription, API or local; setup, architecture) and MCP server |
| [docs/deployment.md](docs/deployment.md) | Containerized batch ingestion (`make build` as a re-runnable job) |
| [docs/development.md](docs/development.md) | Setup, extras, Make targets, tests/CI, env vars |

### Data mart (dbt — generated, not hand-written)

The data mart is documented by dbt itself and is self-contained (model lineage, column
descriptions, tests). Generate and browse it with:

```bash
make docs-dbt        # dbt docs generate && dbt docs serve  (http://localhost:8080)
```

## License

MIT.
