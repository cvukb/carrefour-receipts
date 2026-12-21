---
noteId: "84af4fb055fb11f19ea30b15726f8543"
tags: []

---

{% docs __overview__ %}

# Carrefour Receipts — Data Mart

This is the **dbt documentation** for the Carrefour receipts data mart. It is generated
directly from the dbt project (`dbt docs generate`) and is self-contained: model lineage,
column descriptions and tests all come from the project itself, independent of the
repository README.

## Pipeline

```
Carrefour API ──(curl/cookies)──▶ JSON / CSV in data/
        │
        ▼  dlt  (carrefour_receipts_api.elt.load)
   raw schema in DuckDB
        │
        ▼  dbt
   staging  ──▶  marts  ──▶  marts/analytics
```

## Layers

- **staging** (views) — one model per raw entity, renamed/typed (`stg_receipts`,
  `stg_receipt_lines`, `stg_orders`, `stg_loyalty`...). They read the raw tables through
  the `raw_table` macro, which tolerates missing tables and columns.
- **marts** (tables) — the star schema: facts `fct_receipts`, `fct_receipt_lines`,
  `fct_orders`, `fct_order_lines`, `fct_payments`, `fct_loyalty`; dimensions
  `dim_products` (a Python model: classification and pack sizes), `dim_subcategories`,
  `dim_date`.
- **marts/analytics** (tables) — `int_purchases` and `int_purchase_lines` union both
  channels; the `mart_*` KPIs are built on them, over the gap-free `dim_month_spine`.

## Conventions

- `stg_*` clean & rename only; `int_*` enrich; `fct_*`/`dim_*` are the consumable star
  schema; `mart_*` are aggregate/presentation models.
- Discounts, coupons and cagnotte amounts are positive everywhere from staging on, even
  where the API reports a negative movement.
- An unknown amount is NULL, never 0.

{% enddocs %}


{% docs product_classification %}
One row per distinct product label, with its subcategory and pack size, both read from the
label itself. Three sources, in this order (`classified_by`): `local` decisions
(`data/product_labels.csv`, written by `make classify` and corrected by hand), generic
French keywords (`seed_product_keywords`), and otherwise the VAT rate alone, which only
gives a coarse `category`. Logic: `carrefour_receipts_api.categorization`.
{% enddocs %}


{% docs loyalty_coverage %}
Cagnotte earned and spent per month, with the origin of the figure. The loyalty history
only reaches back about a year; earlier months are summed from the receipts, which report
the same cagnotte (`total_deferred_discount`). Months where no source mentions it are
`unknown`, with a NULL amount: a zero there would be a guess.
{% enddocs %}


{% docs personal_inflation %}
How the price of *the same products* moved, on shelf prices, next to INSEE's food index on
the same months. Buying cheaper brands or more promotions is not deflation, so neither
enters the figure. A personal basket is a small sample: read the 80% interval, and
`basket_share`, before the number itself. Method:
`carrefour_receipts_api.analysis.prices`.
{% enddocs %}


{% docs spend_change %}
Why the last 12 months cost more or less than the 12 before: price, quantity, assortment
(dearer or cheaper choices), checkout discounts, and what is not tied to an article
(coupons, promo codes). The effects add up exactly to the change in the amount paid.
{% enddocs %}


{% docs loyalty_operation_id %}
Key of a fidélité operation: the API's `operationId`, or, for the operations it sends
without one (cagnotte spends), a `no-id-…` key built from their content. The `/loyalty/transactions` endpoint exposes loyalty only at operation
level (date, store, earned, burned, canceled), with no per-item breakdown. The `loyalty`
source is merged on the month `_id`, so DuckDB accumulates history across loads even though
the live API only returns a rolling ~1-year window.
{% enddocs %}


{% docs month_spine %}
A gap-free monthly series from the first to the last receipt month. The observed-date
dimension (`dim_date`) is sparse — months with no shopping are absent — which would make
rolling 3/6/12-month and year-over-year (lag-12) windows span the wrong period. Every
time-series analytics mart left-joins onto this spine so empty months count as zero and
the windows are correct.
{% enddocs %}

{% docs food_content %}

One row per food line, with what it brought home: edible grams, nutrients (Ciqual 2025) and
servings (Daily Dozen, PNNS).

`weight_source` tells how solid the weight is: read on the scale or in the label
(`measured`), a number of pieces times a usual weight (`piece`), or the amount paid divided
by the average price per kilogram of the same food (`price`). A line without any of these is
`unknown` and counts for nothing: the share of spending it represents must be shown next to
any total.

These are purchases for the whole household, not what anyone ate.

{% enddocs %}
