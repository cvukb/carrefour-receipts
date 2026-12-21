"""Months far from the twelve before them, and the subcategory that explains it most.

``score`` counts robust standard deviations; beyond ``UNUSUAL_SCORE`` the month is flagged.
"""


def model(dbt, session):
    dbt.config(materialized="table")

    import pandas as pd

    from carrefour_receipts_api.analysis.forecast import (
        UNUSUAL_SCORE,
        UNUSUAL_WINDOW,
        unusual_scores,
    )

    months = dbt.ref("mart_monthly_overview").df().query("is_complete").sort_values("year_month")
    months = months.reset_index(drop=True)
    lines = dbt.ref("int_purchase_lines").df()
    spend = lines.pivot_table(
        index="year_month",
        columns=lines["subcategory"].fillna("unclassified"),
        values="total_after_discount",
        aggfunc="sum",
        fill_value=0.0,
    ).reindex(months["year_month"], fill_value=0.0)
    totals = months["total_paid"]
    rows = []
    for index, score in enumerate(unusual_scores(totals)):
        past = slice(max(0, index - UNUSUAL_WINDOW), index)
        row = {"year_month": months["year_month"][index], "total_paid": totals[index]}
        if score == score:  # not NaN: enough months before this one
            excess = spend.iloc[index] - spend.iloc[past].mean()
            main = excess.idxmax() if score > 0 else excess.idxmin()
            row |= {
                "usual_spend": totals[past].median(),
                "score": score,
                "is_unusual": abs(score) >= UNUSUAL_SCORE,
                "main_subcategory": main,
                "main_excess": excess[main],
            }
        rows.append({"is_unusual": False, **row})
    types = {
        "year_month": "string",
        "total_paid": "float64",
        "usual_spend": "float64",
        "score": "float64",
        "is_unusual": "bool",
        "main_subcategory": "string",
        "main_excess": "float64",
    }
    return pd.DataFrame(rows, columns=list(types)).astype(types)
