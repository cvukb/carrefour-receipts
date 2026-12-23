# Processing: classification and loading

## Product classification — [categorization.py](../src/carrefour_receipts_api/categorization.py)

A receipt only gives a terse label, cut at about 18 characters. The dbt Python model
`dim_products` reads two things from it: a **subcategory** and a **pack size**.

Decisions come from three places, in this order (`dim_products.classified_by`):

1. `local` — `data/product_labels.csv`: your own decisions. `make classify` fills it by
   asking the model set in `ASSISTANT_MODEL`; you correct it by hand (any subcategory of
   [seed_subcategories.csv](../transform/seeds/seed_subcategories.csv)). Later runs only
   ask about new labels, so corrections stay. The file lists what you buy: git ignores it.
2. `keyword` — [seed_product_keywords.csv](../transform/seeds/seed_product_keywords.csv):
   generic French vocabulary, compared **word by word** (no more "eau" in GATEAU). The
   first keyword of the label wins, and the VAT rate discards impossible answers.
3. `vat` — nothing matched: `subcategory` is NULL and only the 5.5% rate says "food". The
   10% rate says nothing: in a supermarket it is mostly plants.

`make classify` sends labels and VAT rates to the configured provider, nothing else (no
price, date, store or card). With `ollama:` nothing leaves the machine; without the
command, the keywords alone do the job.

`parse_pack_size` reads "6X1.5L" as 9 L in 6 pieces. Articles sold by the piece without
any size stay without a weight.

## ELT — amounts

dlt types a column on the first value it sees. A discount is usually 0, so the column
became an integer and the decimals went to a second column (`…__v_double`) that nothing
read: most discounts were silently lost. The loader now turns every amount into a float
before loading, and the `raw_table` macro merges back the decimals of databases loaded
before that fix: rerunning `make dbt` is enough.

## ELT — Loyalty merge & grain

The loyalty extract is one JSON document **per month** (`_id` = `YYYYMM`) carrying a
`history` array. The `/loyalty/transactions` endpoint returns **operation-level** entries
(`operationId`, `date`, `store`, `earned`, `burned`, `canceled`) — one per shopping trip's
cagnotte movement, **no per-item breakdown**. dlt unnests `history` into the child table
`raw.loyalty__history`, and the `loyalty` resource `merge`s on the month `_id`
([elt/load.py](../src/carrefour_receipts_api/elt/load.py)). So reloading a month replaces its
operations while older months (absent from a fresh ~1-year extract) are kept — DuckDB
**accumulates** history across loads, necessary because the API only returns a rolling
~1-year window (see [api-extraction.md](api-extraction.md)).

`stg_loyalty` keys on the natural `loyalty_operation_id`.

## Loyalty over the whole period

The history covers far fewer months than the receipts. Each receipt also reports the
cagnotte it earned (`total_deferred_discount`) and what was paid with it, so
`mart_loyalty_coverage` completes the history with the receipts and says, for each month,
where the figure comes from:

| `coverage` | `earned_amount` |
| --- | --- |
| `operations` | extracted history: exact, bonuses without a receipt included |
| `operations_empty` | extracted month without any operation: 0 |
| `receipts` | summed from receipts and orders; `earned_gap` measures the difference where both exist |
| `unknown` | NULL: no source mentions the cagnotte that month |

The cagnotte **spent** (`burned_amount`) always comes from the payments on the receipts and
orders, whatever `coverage` says: the history can miss spends. It stays available as
`burned_history`, and `burned_gap` is the difference.

## ELT — Drive orders flatten

Drive order JSON nests each line's price under **dynamic dict keys**
(`attributes.offers[ean][offerId].attributes.price`), which dlt can't unnest into clean tables.
So `_flatten_order` ([elt/load.py](../src/carrefour_receipts_api/elt/load.py)) reshapes each order
in Python into `{header, payments[], lines[]}`, and the `orders` resource `merge`s on
`order_number`. Three traps are handled there:

- articles in a multi-buy offer show **0 units** in the product list; the real ones are in
  `allowanceCharges` and are given back to their line;
- articles chosen by the store as a replacement are nested under the missing one;
- reusable bags are a refundable deposit, flagged and left out of the purchases.

Quantities and amounts are those **delivered**. Orders carry no per-line VAT.

## Do the figures add up?

`mart_purchase_reconciliation` compares products minus discounts with the amount paid, for
each purchase. Store receipts match to the cent (a dbt warning says otherwise); some Drive
orders keep a small gap (weighed articles, refunds, a promo code that did not apply).

Methods behind the analytics marts: [analysis.md](analysis.md).

## Marts — store + Drive unified by `channel`

The star schema keeps **separate facts** (`fct_receipts`/`fct_receipt_lines` and
`fct_orders`/`fct_order_lines`), then unions them line- and order-grain into `int_purchase_lines`
/ `int_purchases` tagged with a `channel` (`store` | `drive`). The analytics marts read those
unions, so every time series is **per (month, channel)** — a BI layer (the dashboard) filters to a
channel or sums across them for an all-channel total. Composite grains are enforced by singular
tests under [transform/tests/](../transform/tests/) (no `dbt_utils` dependency).
