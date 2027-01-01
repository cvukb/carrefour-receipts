"""Shared look of the dashboard: French formats, colours, charts, and their data tables.

Every chart goes through :func:`show`, which puts the figures behind it one click away.
Colours follow what they stand for, on every page: a series never changes hue because a
filter removed another one.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any, Literal

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

NBSP = " "  # thin non-breaking space: French thousands separator
MISSING = "–"
MONTHS_FR = (
    "janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split()
)
MONTHS_SHORT = "janv. févr. mars avr. mai juin juil. août sept. oct. nov. déc.".split()
WEEKDAYS_FR = "lundi mardi mercredi jeudi vendredi samedi dimanche".split()

CATEGORY_LABELS = {
    "food": "Alimentation",
    "hygiene_beauty": "Hygiène et beauté",
    "household": "Maison",
    "other": "Autres",
}
CHANNEL_LABELS = {"store": "Magasin", "drive": "Drive"}


# --- French formats ------------------------------------------------------------
# `value: Any` because they format DataFrame cells: a number, None or NaN.
def number(value: Any, decimals: int = 0) -> str:
    """``1234.5`` -> ``1 235``; a dash when the value is unknown."""
    if value is None or pd.isna(value):
        return MISSING
    text = f"{value:,.{decimals}f}".replace(",", NBSP).replace(".", ",")
    return text if text.strip("-0," + NBSP) else text.replace("-", "")  # no "-0"


def euro(value: Any, decimals: int = 0) -> str:
    """Amount in euros."""
    text = number(value, decimals)
    return text if text == MISSING else f"{text}{NBSP}€"


def percent(value: Any, decimals: int = 0) -> str:
    """Share given as a fraction: ``0.123`` -> ``12 %``."""
    text = number(None if value is None else value * 100, decimals)
    return text if text == MISSING else f"{text}{NBSP}%"


def signed(text: str) -> str:
    """Show the plus sign too."""
    return text if text[0] in f"-{MISSING}" else f"+{text}"


def month_name(year_month: str, *, short: bool = False) -> str:
    """``2026-04`` -> ``avril 2026`` (or ``avr. 2026``)."""
    names = MONTHS_SHORT if short else MONTHS_FR
    return f"{names[int(year_month[5:7]) - 1]} {year_month[:4]}"


# Receipts older than this: time to extract again.
STALE_AFTER_DAYS = 45


def stale_warning(last: date, today: date) -> str | None:
    """What to say when the latest purchase loaded is old."""
    days = (today - last).days
    if days <= STALE_AFTER_DAYS:
        return None
    return (
        f"Le dernier achat chargé date de {days} jours. Une nouvelle extraction est conseillée : "
        "Carrefour ne garde qu'environ un an de fidélité."
    )


def month_ranges(year_months: Sequence[str]) -> str:
    """Consecutive months in words: ``juin 2024 à janvier 2025, mars 2025``."""
    runs: list[list[str]] = []
    for month in sorted(year_months):
        if runs and _month_number(month) == _month_number(runs[-1][-1]) + 1:
            runs[-1].append(month)
        else:
            runs.append([month])
    return ", ".join(
        month_name(run[0]) if len(run) == 1 else f"{month_name(run[0])} à {month_name(run[-1])}"
        for run in runs
    )


def _month_number(year_month: str) -> int:
    return int(year_month[:4]) * 12 + int(year_month[5:7])


# --- Colours -------------------------------------------------------------------
@dataclass(frozen=True)
class Theme:
    """Colours of one mode. ``series`` is in a fixed order, safe for adjacent marks."""

    surface: str
    ink: str
    muted: str
    grid: str
    axis: str
    context: str
    up: str
    down: str
    series: tuple[str, ...]


LIGHT = Theme(
    surface="#ffffff",
    ink="#191919",
    muted="#666666",
    grid="#e7e7e7",
    axis="#c2c2c2",
    context="#a8a8a8",
    up="#ec4647",
    down="#257de0",
    series=("#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2"),
)
DARK = Theme(
    surface="#191919",
    ink="#efefef",
    muted="#9c9c9c",
    grid="#303030",
    axis="#474747",
    context="#6e6e6e",
    up="#eb6263",
    down="#338ced",
    series=("#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b", "#0aac23", "#9887ef"),
)


def theme() -> Theme:
    """Colours matching the mode the reader is in."""
    return DARK if st.context.theme.type == "dark" else LIGHT


def category_colors() -> dict[str, str]:
    """One fixed colour per category."""
    return dict(zip(CATEGORY_LABELS, theme().series, strict=False))


def faded(color: str, opacity: float) -> str:
    """``color`` made transparent, for bands and partial months."""
    red, green, blue = (int(color[i : i + 2], 16) for i in (1, 3, 5))
    return f"rgba({red},{green},{blue},{opacity})"


# --- Charts --------------------------------------------------------------------
def figure(
    *, height: int = 320, unit: str = "", hover: str = "closest", legend: bool = False
) -> go.Figure:
    """Empty chart with the shared style. ``unit`` is appended to the y ticks."""
    colors = theme()
    axis = {
        "color": colors.muted,
        "gridcolor": colors.grid,
        "linecolor": colors.axis,
        "zerolinecolor": colors.axis,
        "tickfont": {"size": 12},
        "fixedrange": True,
    }
    fig = go.Figure()
    fig.update_layout(
        height=height,
        margin={"l": 8, "r": 8, "t": 36 if legend else 12, "b": 8},
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font={"family": "system-ui, sans-serif", "color": colors.muted, "size": 13},
        separators=f",{NBSP}",
        hovermode=hover,
        hoverlabel={
            "bgcolor": colors.surface,
            "bordercolor": colors.axis,
            "font": {"color": colors.ink, "size": 13},
        },
        barcornerradius=4,
        showlegend=legend,
        legend={
            "orientation": "h",
            "x": 0,
            "y": 1.02,
            "yanchor": "bottom",
            "traceorder": "normal",
            "font": {"color": colors.muted},
        },
        xaxis={**axis, "showgrid": False, "automargin": True},
        yaxis={
            **axis,
            "automargin": True,
            "ticksuffix": f"{NBSP}{unit}" if unit else "",
            "exponentformat": "none",  # 10 000, not 10k
            "separatethousands": True,
        },
    )
    return fig


def month_axis(fig: go.Figure, year_months: Sequence[str]) -> None:
    """French month labels, thinned out so that they never overlap."""
    step = max(1, -(-len(year_months) // 12))
    shown = list(year_months)[::-1][::step][::-1]
    fig.update_xaxes(
        type="category",
        categoryorder="array",
        categoryarray=list(year_months),
        tickvals=shown,
        ticktext=[month_name(month, short=True) for month in shown],
        range=[-0.5, len(year_months) - 0.5],
    )


def bar_width(count: int, plot_width: int = 900) -> float:
    """Slot share that keeps bars at 24 pixels or less."""
    return min(0.8, 24 * max(count, 1) / plot_width)


def horizontal_bars(
    labels: Sequence[str],
    values: Sequence[float],
    texts: Sequence[str],
    *,
    colors: str | Sequence[str] | None = None,
    hover: Sequence[str] | None = None,
) -> go.Figure:
    """Ranked bars, largest first, each with its value at the tip."""
    fig = figure(height=60 + 30 * len(labels))
    fig.add_bar(
        x=list(values),
        y=list(labels),
        orientation="h",
        width=0.6,
        marker={"color": colors or theme().series[0]},
        text=list(texts),
        textposition="outside",
        textfont={"color": theme().ink},
        cliponaxis=False,
        hovertext=list(hover or texts),
        hovertemplate="<b>%{hovertext}</b><br>%{y}<extra></extra>",
    )
    low, high = min([0, *values]), max([0, *values])
    # Room for the values at the tips: twice as much on each side when bars go both ways.
    room = (0.4 if low == 0 else 0.6) * ((high - low) or 1)
    fig.update_xaxes(visible=False, range=[low - (room if low < 0 else 0), high + room])
    fig.update_yaxes(autorange="reversed", showgrid=False, tickfont={"size": 13})
    return fig


def show(
    fig: go.Figure, data: pd.DataFrame, key: str, formats: Mapping[str, str] | None = None
) -> None:
    """Draw ``fig`` with ``data`` as a table underneath, for exact values and copying."""
    st.plotly_chart(fig, theme=None, width="stretch", key=key, config={"displayModeBar": False})
    with st.expander("Voir les données"):
        table(data, formats)


def table(data: pd.DataFrame, formats: Mapping[str, str] | None = None) -> None:
    """Data table with French headers; ``formats`` maps a column to euro, percent..."""
    kinds: dict[str, Any] = {
        "euro": lambda: st.column_config.NumberColumn(format="%.0f €"),
        "price": lambda: st.column_config.NumberColumn(format="%.2f €"),
        "percent": lambda: st.column_config.NumberColumn(format="percent"),
        "number": lambda: st.column_config.NumberColumn(format="localized"),
        "date": lambda: st.column_config.DateColumn(format="DD/MM/YYYY"),
    }
    st.dataframe(
        data,
        width="stretch",
        hide_index=True,
        column_config={column: kinds[kind]() for column, kind in (formats or {}).items()},
    )


@dataclass(frozen=True)
class Tile:
    """One key figure. ``good`` colours ``delta``: which way is good news, if any.

    ``note`` is a remark shown in the place of ``delta``, without an arrow.
    """

    label: str
    value: str
    help: str | None = None
    delta: str | None = None
    good: Literal["normal", "inverse", "off"] = "off"
    note: str | None = None


def tiles(*items: Tile) -> None:
    """Row of key figures."""
    for column, item in zip(st.columns(len(items)), items, strict=True):
        column.metric(
            item.label,
            item.value,
            item.note or item.delta,
            delta_color=item.good,
            delta_arrow="off" if item.note else "auto",
            help=item.help,
            border=True,
        )
