"""Entry point of the dashboard: page list, shared filters, freshness of the data.

Reads the dbt marts only. Build them first (``make build``), then ``make dashboard``.
"""

from __future__ import annotations

import streamlit as st

from carrefour_receipts_api import config
from carrefour_receipts_api.dashboard.components import MONTHS_FR
from carrefour_receipts_api.dashboard.data import choose_scope, mart

PAGES = (
    ("views/overview.py", "Vue d'ensemble", ":material/dashboard:"),
    ("views/analysis.py", "Analyse financière", ":material/query_stats:"),
    ("views/prices.py", "Prix et inflation", ":material/trending_up:"),
    ("views/savings.py", "Fidélité et économies", ":material/savings:"),
    ("views/nutrition.py", "Nutrition", ":material/nutrition:"),
    ("views/quality.py", "Qualité des données", ":material/fact_check:"),
    ("views/assistant.py", "Assistant", ":material/chat:"),
)

st.set_page_config(page_title="Courses Carrefour", page_icon="🧾", layout="wide")
page = st.navigation([st.Page(path, title=title, icon=icon) for path, title, icon in PAGES])

purchases = mart("int_purchases")
if purchases.empty:
    st.title(page.title)
    st.warning(
        f"Aucune donnée dans `{config.DUCKDB_PATH}`. Lancer `make build`, puis recharger la "
        "page. Pour essayer sans données personnelles : `make demo`."
    )
    st.stop()

choose_scope()
last_day = purchases["purchase_date"].max()
st.sidebar.caption(
    f"Dernier achat connu : {last_day.day} {MONTHS_FR[last_day.month - 1]} {last_day.year}"
)
page.run()
