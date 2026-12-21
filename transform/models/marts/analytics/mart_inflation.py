"""Personal food inflation over 12 months, next to INSEE's on the same months.

One row per month end that has two complete years behind it. Method, limits and interval:
:mod:`carrefour_receipts_api.analysis.prices`.
"""


def model(dbt, session):
    dbt.config(materialized="table")

    import pandas as pd

    from carrefour_receipts_api.analysis.prices import yearly_inflation

    lines = dbt.ref("int_food_prices").df().rename(columns={"month_number": "period"})
    complete = dbt.ref("dim_month_spine").df().query("is_complete")
    months = complete["year"].astype(int) * 12 + complete["month"].astype(int) - 1
    result = yearly_inflation(lines, months.min(), months.max()) if len(months) else pd.DataFrame()

    cpi = dbt.ref("seed_food_cpi").df()
    cpi["period"] = pd.to_datetime(cpi["month"]).map(lambda d: d.year * 12 + d.month - 1)
    index = cpi.set_index("period")["index_value"].sort_index()
    rows = []
    for row in result.to_dict("records"):
        end = row.pop("period")
        now, before = (
            index.reindex(range(end - 11, end + 1)),
            index.reindex(range(end - 23, end - 11)),
        )
        known = now.notna().all() and before.notna().all()
        rows.append(
            {
                "year_month": f"{end // 12}-{end % 12 + 1:02d}",
                **row,
                "insee_inflation": now.mean() / before.mean() - 1 if known else None,
            }
        )
    types = {
        "year_month": "string",
        "inflation": "float64",
        "inflation_low": "float64",
        "inflation_high": "float64",
        "insee_inflation": "float64",
        "product_count": "int64",
        "basket_share": "float64",
        "basket_share_before": "float64",
    }
    return pd.DataFrame(rows, columns=list(types)).astype(types)
