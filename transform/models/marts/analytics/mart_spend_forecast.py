"""Expected spending: the end of the current month, then the next three months.

"Current" means the month of the last purchase loaded, whatever today's date is. Method,
interval and how the method is chosen: :mod:`carrefour_receipts_api.analysis.forecast`.
"""


def model(dbt, session):
    dbt.config(materialized="table")

    import pandas as pd

    from carrefour_receipts_api.analysis.forecast import (
        HORIZON,
        forecast_month_end,
        forecast_months,
    )

    spine = dbt.ref("dim_month_spine").df().sort_values("month_start")
    purchases = dbt.ref("int_purchases").df()
    day = pd.to_datetime(purchases["purchase_date"])
    as_of = day.max()
    daily = purchases.groupby([purchases["year_month"], day.dt.day])["total_paid"].sum()

    def by_day(month):
        spent = daily.get(month)
        return [0.0] * 31 if spent is None else list(spent.reindex(range(1, 32), fill_value=0.0))

    complete = spine[spine["is_complete"]]["year_month"]
    history = [by_day(month) for month in complete]
    ahead = forecast_months([sum(days) for days in history], HORIZON + 1)

    current = as_of.strftime("%Y-%m")
    spent = sum(by_day(current))
    month_end = forecast_month_end(history, spent, as_of.day)
    rows = []
    if month_end:
        rows.append({"horizon": 0, "method": "usual_rest_of_month", **month_end})
    for row in ahead.to_dict("records"):
        horizon = row.pop("ahead") - 1  # the month after the last complete one is current
        if horizon or not month_end:
            rows.append({"horizon": horizon, **row})
    for row in rows:
        row["as_of"] = as_of
        row["spent_so_far"] = spent if row["horizon"] == 0 else 0.0
        month = as_of.year * 12 + as_of.month - 1 + row["horizon"]
        row["year_month"] = f"{month // 12}-{month % 12 + 1:02d}"
    types = {
        "as_of": "datetime64[ns]",
        "year_month": "string",
        "horizon": "int64",
        "expected": "float64",
        "low": "float64",
        "high": "float64",
        "spent_so_far": "float64",
        "method": "string",
        "typical_error": "float64",
        "replays": "int64",
    }
    return pd.DataFrame(rows, columns=list(types)).astype(types)
