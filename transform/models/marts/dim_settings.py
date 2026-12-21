"""One row: what the receipts cannot tell and the reader declared in ``.env``.

A table rather than constants, so that every figure built on them can be traced, and the
assistant can say which assumption it relies on.
"""


def model(dbt, session):
    dbt.config(materialized="table")

    import pandas as pd

    from carrefour_receipts_api import config

    return pd.DataFrame(
        {
            "gift_voucher_discount": [config.GIFT_VOUCHER_DISCOUNT_PERCENT / 100],
            "household_size": [config.HOUSEHOLD_SIZE],
        }
    ).astype("float64")
