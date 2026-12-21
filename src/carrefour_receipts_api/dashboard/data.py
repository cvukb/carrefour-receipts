"""What the pages read: cached marts, and the period and channel chosen in the sidebar."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import duckdb
import pandas as pd
import streamlit as st

from carrefour_receipts_api import config
from carrefour_receipts_api.dashboard.components import CHANNEL_LABELS, month_name
from carrefour_receipts_api.db import connect_read_only

LAST_12, LAST_24, EVERYTHING, CUSTOM = (
    "12 derniers mois complets",
    "24 derniers mois complets",
    "Toute la période",
    "Personnalisée",
)
BOTH = "Magasin et Drive"


def mart(name: str) -> pd.DataFrame:
    """One table of the database; empty when it does not exist."""
    path = Path(config.DUCKDB_PATH)
    return _read(name, str(path), path.stat().st_mtime if path.exists() else 0.0)


@st.cache_data(show_spinner=False)
def _read(name: str, db_path: str, modified: float) -> pd.DataFrame:  # modified: cache key
    if not modified:
        return pd.DataFrame()
    connection = connect_read_only(db_path)
    try:
        return connection.sql(f"select * from {name}").df()
    except duckdb.CatalogException:
        return pd.DataFrame()
    finally:
        connection.close()


def subcategory_labels() -> dict[str, str]:
    """French name of every subcategory."""
    names = mart("dim_subcategories")
    return dict(zip(names["subcategory"], names["label_fr"], strict=True)) if len(names) else {}


@dataclass(frozen=True)
class Scope:
    """Months ``first`` to ``last`` (``YYYY-MM``, inclusive), for one channel or all."""

    first: str
    last: str
    channel: str | None = None

    @property
    def label(self) -> str:
        """The scope in words."""
        months = (
            month_name(self.first)
            if self.first == self.last
            else f"{month_name(self.first)} à {month_name(self.last)}"
        )
        return f"{months}, {CHANNEL_LABELS[self.channel].lower()}" if self.channel else months

    def rows(self, name: str) -> pd.DataFrame:
        """Rows of a mart inside the scope (the channel only applies if it has one)."""
        data = mart(name)
        if data.empty:
            return data
        kept = data["year_month"].between(self.first, self.last)
        if self.channel and "channel" in data:
            kept &= data["channel"] == self.channel
        return data[kept]

    def months(self) -> pd.DataFrame:
        """Every month of the scope, including those without any purchase."""
        return self.rows("dim_month_spine").sort_values("year_month")

    def before(self) -> Scope | None:
        """The same number of months just before, if the history reaches that far."""
        spine = mart("dim_month_spine")
        complete = spine[spine["is_complete"]]["year_month"].sort_values().tolist()
        span = len(self.months())
        if self.first not in complete or complete.index(self.first) < span:
            return None
        start = complete.index(self.first) - span
        return Scope(complete[start], complete[start + span - 1], self.channel)


def scope() -> Scope:
    """What the sidebar currently selects."""
    return st.session_state["scope"]


def choose_scope() -> Scope:
    """Draw the sidebar filters shared by every page."""
    spine = mart("dim_month_spine").sort_values("year_month")
    months = spine["year_month"].tolist()
    complete = spine[spine["is_complete"]]["year_month"].tolist() or months
    years = sorted({month[:4] for month in months}, reverse=True)
    choices = [LAST_12, LAST_24, EVERYTHING, *years, CUSTOM]
    if len(complete) <= 12:
        choices.remove(LAST_24)
    period = st.sidebar.selectbox("Période", choices, key="period")
    if period == LAST_12:
        first, last = complete[-12:][0], complete[-1]
    elif period == LAST_24:
        first, last = complete[-24:][0], complete[-1]
    elif period == EVERYTHING:
        first, last = months[0], months[-1]
    elif period == CUSTOM:
        first, last = st.sidebar.select_slider(
            "Du mois au mois",
            months,
            value=(months[0], months[-1]),
            format_func=lambda month: month_name(month, short=True),
            key="months",
        )
    else:
        inside = [month for month in months if month[:4] == period]
        first, last = inside[0], inside[-1]

    channels = sorted(mart("int_purchases")["channel"].unique().tolist(), reverse=True)
    channel = None
    if len(channels) > 1:
        channel = st.sidebar.selectbox(
            "Canal",
            [BOTH, *channels],
            format_func=lambda c: CHANNEL_LABELS.get(c, BOTH),
            key="channel",
        )
        channel = None if channel == BOTH else channel
    chosen = Scope(first, last, channel)
    st.session_state["scope"] = chosen
    return chosen
