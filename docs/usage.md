# Usage guide

End-to-end walkthrough: from a fresh clone to a running dashboard, then keeping
your data up to date over time. For the "why" behind each step see
[architecture.md](architecture.md); for troubleshooting auth see
[api-extraction.md](api-extraction.md).

---

## 1. One-time setup

```bash
git clone <repo>
cd carrefour_receipts

# The whole stack and the extraction libraries. Google Chrome or Microsoft Edge must be
# installed for the login (Brave and Safari are not supported).
uv sync --extra all --extra scraping

cp .env.example .env
```

You can set your card numbers in `.env`:

```ini
LOYALTY_CARD_NUMBER=<your fidélité card number>
PASS_CARD_NUMBER=<your Pass Mastercard number, if any>
```

…but you don't have to — the **auth service (step 2)** captures them for you (read from the
my-cards JSON on login, or entered in its form) and stores them in `data/secrets.yml`.
`.env` always overrides that file if both are set.

Two settings describe what no receipt says: `GIFT_VOUCHER_DISCOUNT_PERCENT` (vouchers you buy
below their value) and `HOUSEHOLD_SIZE` (for the per-person nutrition view).

Everything else has sensible defaults (see [development.md](development.md#environment-variables)).
The `data/` directory is git-ignored; all personal data stays there.

---

## 2. Get cookies from Carrefour (first time and when they expire)

The Carrefour portal uses Cloudflare Turnstile — you must log in via a real browser
once. The **auth service** automates this:

```bash
make auth-service   # starts FastAPI on http://localhost:8000
```

Open `http://localhost:8000` and click **Open browser & capture cookies**. A browser opens on
the shop's home page: click the account icon and sign in. When you come back from the login
page (or stay ten seconds on your account page if already signed in), the service:

1. writes `data/cookies.txt`
2. reads your **loyalty / Pass card numbers** and saves them to `data/secrets.yml`
3. shows a **confirmation page** with both card numbers and the cookie count

If a number is missing, enter it in the *Loyalty / fidélité card* form of the main page. The
loyalty number is the full one, starting with `913572`.

> The service keeps running after a successful login — stop it with `Ctrl+C`.

Cookies live for several weeks. When requests start returning 403, repeat this step.
See [api-extraction.md](api-extraction.md) for details on the Cloudflare bypass.

---

## 3. Extract your data

Pick the record type with `--type` (receipts are the default):

```bash
uv run python -m carrefour_receipts_api.user_api_extractor --type receipt
uv run python -m carrefour_receipts_api.user_api_extractor --type loyalty_operation
uv run python -m carrefour_receipts_api.user_api_extractor --type order   # Drive orders
```

This writes JSON under a **dated folder per extraction run**:
- `data/{YYYYMMDD}/…_receipts_scroll_N.json` — receipt list pages
- `data/{YYYYMMDD}/…_receipt_{id}_details.json` — individual receipt details
- `data/{YYYYMMDD}/…_loyalty_operations_all.json` — one document **per month**, each
  carrying a `history` array of loyalty line items
- `data/{YYYYMMDD}/…_order_{id}_details.json` — individual Drive order details

All three record types are plain JSON.

The extractor logs the addresses it calls, **card numbers included**: mask them before
sharing its output.

### Pointing the loader at your files

Each run creates a **new dated folder**, but you don't chase the date in `.env` — point
both sources at `data` **once**:

```ini
RECEIPTS_SOURCE_DIR=data          # parent dir, NOT a single dated subfolder
LOYALTY_SOURCE_DIR=data           # loyalty JSON co-locates under data/{YYYYMMDD}/
ORDERS_SOURCE_DIR=data            # Drive order JSON co-locates there too
```

Each resource scans its dir recursively (`rglob("*.json")`) and picks its own docs
(receipts have an `id`; loyalty months have a `history` array; orders have an
`attributes.productList`), so they pick up **every** dated subfolder from **every** run
automatically. Receipts `merge` on `id`, loyalty on the month `_id`, orders on
`order_number` — accumulating history in DuckDB across runs. So after the first time,
step 3 → step 4 needs no `.env` change.

---

## 4. Load into DuckDB and build the data mart

```bash
make build
# = dlt load (receipts + loyalty) → raw.* then dbt build (staging → marts → analytics)
```

Or step by step:

```bash
make elt    # dlt only  →  raw.*
make dbt    # dbt only  →  star schema + analytics marts
```

The first full build takes ~10 s on the fixtures; real data takes longer depending on
receipt count.

---

## 5. Explore the data mart

```bash
# Interactive dbt documentation site (models, lineage, column descriptions, tests)
make docs-dbt
# = cd transform && dbt docs generate && dbt docs serve  →  http://localhost:8080
```

Or query DuckDB directly:

```bash
uv run python -c "
import duckdb
con = duckdb.connect('carrefour.duckdb')
print(con.execute('select year_month, total_paid from main.mart_monthly_spend order by 1 desc limit 6').df())
"
```

---

## 6. Launch the dashboard

```bash
make dashboard   # →  http://localhost:8501
```

Seven pages: overview, financial analysis, prices and inflation, loyalty and savings,
nutrition, data quality, assistant (`make assistant`). The period and channel chosen in the
sidebar apply to all of them. See [dashboard.md](dashboard.md), also for the Docker variant.

---

## 7. Periodic refresh (monthly or quarterly)

Run steps **2 → 3 → 4** again. Key points:

| Data | Behaviour on re-run |
|---|---|
| **Receipts** | Merged on `id` — updated in place, new ones added. Running twice = same result. |
| **Loyalty** | Merged on the month — DuckDB accumulates across loads. **Don't delete `carrefour.duckdb` between runs** (except a deliberate full rebuild). |

> Loyalty's API only returns the most recent months (seven in the last extract, a year at
> most), so **re-extract every six months** to keep the history continuous; older months
> already in DuckDB are preserved either way, and months never extracted are completed from
> the receipts ([how](processing.md#loyalty-over-the-whole-period)).
> Receipts are unaffected (they accumulate regardless).

Typical refresh:

```bash
make auth-service          # if cookies expired
uv run python -m carrefour_receipts_api.user_api_extractor --type receipt
uv run python -m carrefour_receipts_api.user_api_extractor --type loyalty_operation
uv run python -m carrefour_receipts_api.user_api_extractor --type order
make build                 # incremental load (recursive glob + merge) + dbt rebuild
make dashboard
```

No `.env` change between runs: with `RECEIPTS_SOURCE_DIR=data` / `LOYALTY_SOURCE_DIR=data`
the recursive globs pick up the new dated folder, and the merge keys deduplicate against
what's already in DuckDB.

---

## 8. Full rebuild from scratch

```bash
make clean     # removes carrefour.duckdb, dbt artifacts and dlt pipeline state
# point .env at ALL your archived extracts (or a merged source dir)
make build
```

If you have multiple extract directories (e.g. `data/20240601`, `data/20250101`),
set `RECEIPTS_SOURCE_DIR` / `LOYALTY_SOURCE_DIR` to a parent that contains them all — both
resources scan recursively (`rglob("*.json")`). The merge keys (receipt `id`, loyalty
month `_id`) deduplicate overlapping documents automatically.

---

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| Extractor returns 403 | Cookies expired | Re-run `make auth-service` → click *Open browser & capture cookies* |
| `dbt build` fails on `stg_loyalty` | No loyalty JSON loaded (`raw.loyalty` absent) | Run the loyalty extraction (`--type loyalty_operation`), check `LOYALTY_SOURCE_DIR`, then `make elt` |
| Dashboard says "Aucune donnée" | `dbt build` not run yet | `make build` |
| Duplicate loyalty rows in DuckDB | Unlikely; if seen after a schema change to `loyalty_operation_id` | `make clean && make build` with all archived files |
| `make elt` fails with `Catalog Error: Table … does not exist! Did you mean raw_staging.…?` | A previous dlt load was interrupted, leaving its schema out of sync with DuckDB | `make clean && make build` (clears the dlt pipeline state too) |
