# carrefour_receipts

Personal grocery analytics: extraction → dlt → DuckDB → dbt → Streamlit, assistant and MCP server.
Single user, runs on their own machine. **The repository is public; the data is private.**

## Never

- Commit a real amount, product label, store, date of purchase or card number: not in code,
  tests, docs, commit messages or screenshots. Tests use fictional data
  (`demo_data.py`, `tests/fixtures/`).
- Read, print or ask for the values in `.env` and `data/secrets.yml` (cookies, card numbers,
  keys). Names and defaults are in `.env.example`; a harmless setting may be appended to
  `.env` without showing it; ask the user for any value you need.
- Send personal data (amounts, labels, stores, names, e-mail) to an outside service: web
  searches and documentation lookups included. Names of the user's own providers (bank,
  insurer, voucher seller) stay out of the repository too.
- Skip a hook (`--no-verify`): fix what it reports.
- Run something billed or using the model quota (`make eval-assistant`, `make classify`, a real
  API call) without being asked. Tests simulate the model.
- Commit, push or open a pull request without being asked. `main` changes through a branch
  and a pull request.
- Work around a site that refuses automated access.

## Check your work

`make lint format-check typecheck test`, plus `make dbt` when `transform/` changed. A dashboard
change also needs a look at the page (`make demo`: fictional data, separate database).

Test a setting the way the user sets it, in `.env`, not exported in the shell. Say what was
not verified (a page not looked at, a Docker image not built).

`make build` and `make dbt` write to the user's own `carrefour.duckdb`; `make clean` deletes it,
along with loyalty months Carrefour no longer serves. Back it up before anything that could
damage it. Copies of real data go to `$TMPDIR` only, and are deleted at the end.

## Rules that are easy to break

- **Unknown is NULL, never 0** (loyalty months, weights, nutrients). Show the share that is
  known; say what is estimated.
- **When two sources disagree**, one is the reference and the other stays visible as a second
  figure (cagnotte spent: payments first, loyalty history second).
- **Card numbers stay in `raw` and `stg_`.** Any table named `fct_`, `dim_`, `int_` or `mart_` is
  readable by the assistant and the MCP server, so by a model provider.
- **Describe new models and columns in the dbt YAML**: the assistant reads those descriptions.
- **Store and Drive** are separate facts, joined in `int_purchases` / `int_purchase_lines`
  under `channel`. Analytics start from those two.
- **Settings go through `config.py` and `.env`**, with an entry in `.env.example`. dbt Python
  models read them from there too, not from dbt vars.
- **Reference data has a source**, written next to it. State facts; do not copy text from books
  or sites.
- The interface is in French; code, docs and commit messages are in English.

## Traps

- `raw_table` returns an empty relation when a raw table is missing, so dbt builds an empty
  database almost without complaint. A date error in `mart_spend_forecast` usually means dbt
  opened the wrong file: check `DUCKDB_PATH`.
- dbt loads `.env` by itself and runs from `transform/`; the CI has no `.env`. "Passes in CI, fails
  here" often starts there.
- DuckDB views store the database name: a copy must also be called `carrefour.duckdb`.
- The mypy scope is written twice: `STACK` in the Makefile and `.pre-commit-config.yaml`.
- A new fictional card number must be added to `.gitleaks.toml`.

## Read before changing

| Area | Doc |
| --- | --- |
| Login, extraction | `docs/api-extraction.md` |
| Loading, classification, loyalty, Drive | `docs/processing.md` |
| Inflation, savings, forecast | `docs/analysis.md` |
| Nutrition | `docs/nutrition.md` |
| Dashboard, adding a page | `docs/dashboard.md` |
| Assistant, SQL guard, MCP | `docs/assistant.md` |
| Setup, commands, tests, settings | `docs/development.md` |
| Containers | `docs/deployment.md` |

## Keeping this file useful

Add a line only for a mistake that was actually made and that neither the code, a test nor a doc
would prevent. Prefer a test to a rule. Remove what has become false in the same change. How
things work belongs in `docs/`; personal preferences do not belong here.
