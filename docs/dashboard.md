# Dashboard

A multi-page [Streamlit](https://streamlit.io/) app over the dbt marts, in French.

| Page | Answers | Main models |
|---|---|---|
| Vue d'ensemble | how much, on what, which months stand out | `int_purchases`, `int_purchase_lines`, `mart_unusual_months` |
| Analyse financière | why the spending changed, habits, forecast | `mart_spend_change`, `mart_spend_forecast` |
| Prix et inflation | personal inflation next to INSEE's, products behind it | `mart_inflation`, `mart_price_index`, `mart_product_summary` |
| Fidélité et économies | real discount rate, cagnotte, unknown months | `mart_monthly_overview`, `mart_loyalty_coverage` |
| Nutrition | servings, nutrients and cost against the Daily Dozen and the French guidelines | `mart_nutrition`, `mart_food_servings`, `dim_nutrition_targets` |
| Qualité des données | what the other pages rest on, what is missing | `mart_purchase_reconciliation`, `dim_products` |
| Assistant | your own questions, in French | see [assistant.md](assistant.md) |

Methods and limits of the figures: [analysis.md](analysis.md), [nutrition.md](nutrition.md).

## Run

```bash
make build        # dlt load + dbt build -> ./carrefour.duckdb
make dashboard    # -> http://localhost:8501 (this machine only)
make assistant    # same, with the assistant page
make demo         # same, on three fictional years: no personal data needed
```

The database is opened read-only, so the dashboard can stay open. After a new
`make build`, reload the page: the cache follows the file's modification time.

## Good to know

- **Filters** (period, channel) are shared by the pages. Prices and data quality use the
  whole history and say so.
- **Incomplete months** (the last one, usually) are faded, and left out of comparisons.
- **Unknown loyalty is never zero.** Carrefour keeps about a year of loyalty history;
  older months are rebuilt from the receipts when these mention it. The others are
  hatched, and excluded from the totals.
- **Nutrition is about purchases**, not intake. It is shown per 2,000 kcal bought; the
  per-person view depends on `HOUSEHOLD_SIZE` in `.env`.
- **Every chart has its table**, under "Voir les données".
- **Light and dark** follow the system setting. Colours are in
  [.streamlit/config.toml](../.streamlit/config.toml) (interface) and
  [components.py](../src/carrefour_receipts_api/dashboard/components.py) (charts).

## Add a page

1. Write `dashboard/views/<name>.py`: read data with `scope().rows("<mart>")` or
   `mart("<mart>")`, draw with `figure()` / `horizontal_bars()`, display with `show()`.
2. List it in `PAGES` ([Dashboard.py](../src/carrefour_receipts_api/dashboard/Dashboard.py)).
3. Add its title to [test_dashboard.py](../tests/integration/test_dashboard.py), which opens
   every page on full, tiny, one-channel and missing databases.

## Run with Docker

The image ships only the dashboard and expects a database built on the host, mounted
read-only at `/data/carrefour.duckdb`. The assistant is not included.

```bash
make docker-build
make docker-run         # -> http://localhost:8501
# or: docker compose up --build
```
