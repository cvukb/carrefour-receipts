"""Personal food price level per quarter, next to INSEE's, both 100 in the first quarter.

Only full quarters: a quarter seen in part would compare its months with whole ones.
Method, limits and interval: :mod:`carrefour_receipts_api.analysis.prices`.
"""


def model(dbt, session):
    dbt.config(materialized="table")

    import pandas as pd

    from carrefour_receipts_api.analysis.prices import quarterly_index

    spine = dbt.ref("dim_month_spine").df().query("is_complete")
    numbers = spine["year"].astype(int) * 12 + spine["month"].astype(int) - 1
    months_seen = numbers.groupby(numbers // 3).size()
    full = months_seen[months_seen == 3].index

    lines = dbt.ref("int_food_prices").df()
    lines["period"] = lines["month_number"] // 3
    result = quarterly_index(lines[lines["period"].isin(full)])

    cpi = dbt.ref("seed_food_cpi").df()
    month = pd.to_datetime(cpi["month"])
    quarter = (month.dt.year * 12 + month.dt.month - 1) // 3
    by_quarter = cpi.groupby(quarter)["index_value"].agg(["mean", "size"])
    index = by_quarter.loc[by_quarter["size"] == 3, "mean"]
    if len(result):
        level = result["period"].map(index)
        result["insee_index"] = 100 * level / level.iloc[0]
        result["quarter_start"] = [
            pd.Timestamp(year=p // 4, month=p % 4 * 3 + 1, day=1).date() for p in result["period"]
        ]
        result["quarter_label"] = [f"T{p % 4 + 1} {p // 4}" for p in result["period"]]
    types = {
        "quarter_start": "datetime64[ns]",
        "quarter_label": "string",
        "price_index": "float64",
        "index_low": "float64",
        "index_high": "float64",
        "insee_index": "float64",
        "product_count": "int64",
        "basket_share": "float64",
    }
    return pd.DataFrame(result, columns=list(types)).astype(types)
