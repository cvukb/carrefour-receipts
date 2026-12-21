"""Plotly figures for the assistant.

The model only picks columns and a chart type; the figure is built here. It therefore
cannot invent data points, and every chart looks the same.
"""

from __future__ import annotations

from typing import Literal

import pandas as pd
import plotly.graph_objects as go

ChartKind = Literal["line", "bar"]
MAX_SERIES = 8


def build_chart(
    df: pd.DataFrame,
    kind: ChartKind,
    x: str,
    y: list[str],
    title: str,
    color: str | None = None,
) -> go.Figure:
    """Build a figure from a query result; ``ValueError`` explains an invalid request."""
    if df.empty:
        raise ValueError("Le résultat est vide : rien à tracer.")
    missing = [c for c in [x, *y, *([color] if color else [])] if c not in df.columns]
    if missing or not y:
        raise ValueError(f"Colonnes absentes : {missing}. Disponibles : {list(df.columns)}.")
    if color and len(y) > 1:
        raise ValueError("`color` ne se combine pas avec plusieurs colonnes `y`.")

    if color:
        df = df.assign(**{color: df[color].fillna("non renseigné").astype(str)})
        names = df.groupby(color)[y[0]].sum().sort_values(ascending=False).index
        if len(names) > MAX_SERIES:
            raise ValueError(f"{len(names)} séries, {MAX_SERIES} au maximum : filtre ou regroupe.")
        series = [(name, df[df[color] == name], y[0]) for name in names]
    else:
        series = [(column, df, column) for column in y]

    figure = go.Figure()
    for name, part, column in series:
        values = pd.to_numeric(part[column], errors="coerce")
        if values.notna().sum() == 0:
            raise ValueError(f"La colonne '{column}' n'est pas numérique.")
        if kind == "line":
            ordered = part.assign(_y=values).sort_values(x)
            figure.add_scatter(x=ordered[x], y=ordered["_y"], name=name, mode="lines+markers")
        else:
            figure.add_bar(x=part[x], y=values, name=name)
    figure.update_layout(
        title=title, showlegend=len(series) > 1, separators=", ", hovermode="x unified"
    )
    return figure
