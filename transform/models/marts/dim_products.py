"""One row per distinct product label: what it is, and how much it contains.

The label is all a receipt gives, so classification and pack size are read from it (see
:mod:`carrefour_receipts_api.categorization`). Decision order, kept in ``classified_by``:

- ``local``: the file written by ``make classify`` and corrected by hand;
- ``keyword``: the generic French keywords of ``seed_product_keywords``;
- ``vat``: nothing matched. ``subcategory`` is NULL and ``category`` only follows the VAT
  rate (5.5% is food, anything else is 'other').

``food`` then picks, inside the subcategory, the row of ``seed_foods`` that holds piece
weights and nutrients.
"""


def model(dbt, session):
    dbt.config(materialized="table")

    import pandas as pd

    from carrefour_receipts_api import config
    from carrefour_receipts_api.categorization import (
        Classifier,
        FoodFinder,
        PackSize,
        parse_pack_size,
        read_decisions,
    )

    store = dbt.ref("stg_receipt_lines").df()[["product_label", "vat_percentage"]]
    drive = dbt.ref("stg_order_lines").df()[["product_label", "packaging"]]
    labels = (
        pd.concat([store, drive], ignore_index=True)
        .dropna(subset=["product_label"])
        .sort_values(["product_label", "packaging", "vat_percentage"])  # same pick every time
        .groupby("product_label", as_index=False)
        .first()
    )
    subcategories = dbt.ref("seed_subcategories").df()
    classifier = Classifier(
        dbt.ref("seed_product_keywords").df().to_dict("records"),
        subcategories.to_dict("records"),
    )
    foods = dbt.ref("seed_foods").df()
    finder = FoodFinder(foods.astype(object).where(foods.notna(), None).to_dict("records"))
    category_of = dict(zip(subcategories["subcategory"], subcategories["category"], strict=True))
    decisions = read_decisions(config.PRODUCT_LABELS_FILE)

    rows = []
    for label, vat, packaging in labels[
        ["product_label", "vat_percentage", "packaging"]
    ].itertuples(index=False):
        vat = vat if isinstance(vat, str) else None
        local = decisions.get(label, {}).get("subcategory")
        subcategory = local if local in category_of else classifier.classify(label, vat)
        size = parse_pack_size(label)
        if size.grams is None and size.milliliters is None and isinstance(packaging, str):
            size = parse_pack_size(packaging)
        if subcategory in ("alcohol", "soft_drink") and size.pieces in (70, 75):
            size = PackSize(milliliters=size.pieces * 10)  # "75 BORDEAUX" is a 75 cl bottle
        rows.append(
            {
                "product_label": label,
                "vat_percentage": vat,
                "category": category_of.get(subcategory, "food" if vat == "5.5" else "other"),
                "subcategory": subcategory,
                "food": finder.find(label, subcategory),
                "classified_by": "local"
                if local in category_of
                else ("keyword" if subcategory else "vat"),
                "pack_grams": size.grams,
                "pack_ml": size.milliliters,
                "pack_pieces": size.pieces,
            }
        )
    types = {
        "product_label": "string",
        "vat_percentage": "string",
        "category": "string",
        "subcategory": "string",
        "food": "string",
        "classified_by": "string",
        "pack_grams": "float64",
        "pack_ml": "float64",
        "pack_pieces": "Int64",
    }
    return pd.DataFrame(rows, columns=list(types)).astype(types)
