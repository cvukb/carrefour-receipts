"""Prices: personal food inflation next to INSEE's, and the products behind it."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from carrefour_receipts_api.dashboard.components import (
    Tile,
    euro,
    faded,
    figure,
    horizontal_bars,
    month_axis,
    month_name,
    number,
    percent,
    show,
    signed,
    theme,
    tiles,
)
from carrefour_receipts_api.dashboard.data import mart

INSEE_URL = "https://www.insee.fr/fr/statistiques/serie/011813717"


def headline(inflation: pd.DataFrame) -> None:
    last = inflation.iloc[-1]
    personal, insee = last["inflation"], last["insee_inflation"]
    tiles(
        Tile(
            "Votre inflation alimentaire",
            signed(percent(personal, 1)),
            "Les mêmes produits, au prix rayon : 12 mois contre les 12 précédents.",
        ),
        Tile(
            "Marge d'incertitude",
            f"{signed(percent(last['inflation_low'], 1))} à "
            f"{signed(percent(last['inflation_high'], 1))}",
            "Un panier personnel est un petit échantillon. 8 chances sur 10 d'être dedans.",
        ),
        Tile("Inflation INSEE", signed(percent(insee, 1)), "Alimentation, mêmes mois."),
        Tile(
            "Panier comparé",
            percent(last["basket_share"]),
            f"{number(last['product_count'])} produits retrouvés d'une année à l'autre.",
        ),
    )
    inside = last["inflation_low"] <= insee <= last["inflation_high"]
    if pd.isna(insee):
        verdict = "L'indice INSEE de ces mois manque : lancer `make refresh-cpi`."
    elif inside:
        verdict = "L'écart avec l'INSEE est dans la marge d'incertitude : pas de vraie différence."
    else:
        verdict = (
            f"Vos prix ont augmenté **{'plus' if personal > insee else 'moins'} vite** que "
            "l'indice INSEE, au-delà de la marge d'incertitude."
        )
    st.markdown(f"12 mois jusqu'à {month_name(last['year_month'])}. {verdict}")


def rolling(inflation: pd.DataFrame) -> None:
    st.subheader("Inflation sur 12 mois, mois après mois")
    colors = theme()
    fig = figure(unit="%", hover="x unified", legend=True)
    _band(fig, inflation["year_month"], inflation["inflation_low"], inflation["inflation_high"])
    for name, column, color in (
        ("INSEE, alimentation", "insee_inflation", colors.context),
        ("Votre panier", "inflation", colors.series[0]),
    ):
        fig.add_scatter(
            name=name,
            x=inflation["year_month"],
            y=100 * inflation[column],
            mode="lines",
            line={"color": color, "width": 2},
            hovertemplate="%{y:+.1f} %",
        )
    fig.add_hline(y=0, line={"color": colors.axis, "width": 1})
    month_axis(fig, inflation["year_month"].tolist())
    show(
        fig,
        pd.DataFrame(
            {
                "12 mois jusqu'à": inflation["year_month"].map(month_name),
                "Votre panier": inflation["inflation"],
                "Bas": inflation["inflation_low"],
                "Haut": inflation["inflation_high"],
                "INSEE": inflation["insee_inflation"],
                "Panier comparé": inflation["basket_share"],
                "Produits": inflation["product_count"],
            }
        ),
        "prices-rolling",
        dict.fromkeys(["Votre panier", "Bas", "Haut", "INSEE", "Panier comparé"], "percent"),
    )


def level(index: pd.DataFrame) -> None:
    st.subheader("Niveau des prix depuis le début")
    colors, first, last = theme(), index.iloc[0], index.iloc[-1]
    st.markdown(
        f"Un panier alimentaire de 100 € au {first['quarter_label']} coûte environ "
        f"**{euro(last['price_index'])}** au {last['quarter_label']}"
        + (
            f", contre {euro(last['insee_index'])} selon l'INSEE."
            if pd.notna(last["insee_index"])
            else "."
        )
    )
    fig = figure(hover="x unified", legend=True)
    _band(fig, index["quarter_label"], index["index_low"], index["index_high"], scale=1)
    for name, column, color in (
        ("INSEE, alimentation", "insee_index", colors.context),
        ("Votre panier", "price_index", colors.series[0]),
    ):
        fig.add_scatter(
            name=name,
            x=index["quarter_label"],
            y=index[column],
            mode="lines",
            line={"color": color, "width": 2},
            hovertemplate="%{y:.1f}",
        )
    fig.update_xaxes(type="category", range=[-0.5, len(index) - 0.5])
    show(
        fig,
        pd.DataFrame(
            {
                "Trimestre": index["quarter_label"],
                "Votre panier": index["price_index"].round(1),
                "Bas": index["index_low"].round(1),
                "Haut": index["index_high"].round(1),
                "INSEE": index["insee_index"].round(1),
                "Panier comparé": index["basket_share"],
            }
        ),
        "prices-level",
        {"Panier comparé": "percent"},
    )
    st.caption(
        f"Base 100 au {first['quarter_label']}. Source de l'indice alimentaire : "
        f"[Insee, série 011813717]({INSEE_URL})."
    )


def _band(fig, x, low, high, *, scale: float = 100) -> None:
    color = theme().series[0]
    edge = {"width": 0, "color": color}
    fig.add_scatter(
        x=x, y=scale * high, mode="lines", line=edge, hoverinfo="skip", showlegend=False
    )
    fig.add_scatter(
        name="Marge d'incertitude",
        x=x,
        y=scale * low,
        mode="lines",
        line=edge,
        fill="tonexty",
        fillcolor=faded(color, 0.12),
        hoverinfo="skip",
    )


def movers() -> None:
    st.subheader("Les hausses et les baisses qui comptent")
    products = mart("mart_product_summary")
    products = products[products["price_effect"].notna() & (products["price_effect"].abs() >= 0.5)]
    if products.empty:
        st.info("Pas encore de produit acheté deux années de suite.")
        return
    ranked = products.sort_values("price_effect", ascending=False)
    up = ranked[ranked["price_effect"] > 0].head(8)
    down = ranked[ranked["price_effect"] < 0].tail(8)[::-1]
    colors = theme()
    for column, title, part, color in zip(
        st.columns(2, gap="large"),
        ("**Ont coûté plus cher**", "**Ont coûté moins cher**"),
        (up, down),
        (colors.up, colors.down),
        strict=True,
    ):
        with column:
            st.markdown(title)
            if part.empty:
                st.caption("Aucun produit.")
                continue
            show(
                horizontal_bars(
                    part["product_label"].tolist(),
                    part["price_effect"].abs().tolist(),
                    [signed(euro(value)) for value in part["price_effect"]],
                    colors=color,
                    hover=[
                        f"{signed(percent(row.price_change))} : {euro(row.price_before, 2)} → "
                        f"{euro(row.price_now, 2)}{' le kg' if row.is_sold_by_weight else ''}"
                        for row in part.itertuples()
                    ],
                ),
                pd.DataFrame(
                    {
                        "Libellé": part["product_label"],
                        "Prix avant": part["price_before"],
                        "Prix maintenant": part["price_now"],
                        "Évolution": part["price_change"],
                        "Effet sur l'année": part["price_effect"],
                    }
                ),
                f"prices-movers-{title}",
                {
                    "Prix avant": "price",
                    "Prix maintenant": "price",
                    "Évolution": "percent",
                    "Effet sur l'année": "price",
                },
            )
    st.caption(
        f"12 mois jusqu'à {month_name(products['window_month'].iloc[0])}, contre les 12 "
        "précédents. L'effet tient compte des quantités achetées : une forte hausse sur un "
        "produit rare pèse peu."
    )


def one_product() -> None:
    st.subheader("Suivre un produit")
    prices = mart("mart_product_prices")
    counts = prices.groupby("product_label").agg(
        months=("year_month", "nunique"), lines=("line_count", "sum")
    )
    tracked = counts[counts["months"] >= 3].sort_values("lines", ascending=False)
    if tracked.empty:
        st.info("Aucun produit acheté sur au moins trois mois différents.")
        return
    label = st.selectbox(
        "Produit",
        tracked.index,
        help="Produits achetés sur au moins trois mois, du plus fréquent au moins fréquent.",
        key="product",
    )
    rows = prices[prices["product_label"] == label]
    monthly = (
        rows.assign(spend=rows["avg_unit_price"] * rows["line_count"])
        .groupby("year_month")[["spend", "line_count"]]
        .sum()
    )
    monthly["price"] = monthly["spend"] / monthly["line_count"]
    colors = theme()
    fig = figure(height=260, unit="€")
    fig.add_scatter(
        x=monthly.index,
        y=monthly["price"],
        mode="lines+markers",
        line={"color": colors.series[0], "width": 2},
        marker={"size": 9, "line": {"color": colors.surface, "width": 2}},
        hovertext=[month_name(month) for month in monthly.index],
        hovertemplate="<b>%{y:.2f} €</b><br>%{hovertext}<extra></extra>",
    )
    spine = mart("dim_month_spine")["year_month"].sort_values()
    month_axis(fig, spine[spine.between(monthly.index.min(), monthly.index.max())].tolist())
    fig.update_yaxes(rangemode="tozero")
    show(
        fig,
        pd.DataFrame(
            {"Mois": [month_name(m) for m in monthly.index], "Prix": monthly["price"].to_numpy()}
        ),
        "prices-product",
        {"Prix": "price"},
    )
    unit = "au kilo" if rows["is_sold_by_weight"].any() else "à l'article"
    st.caption(f"Prix rayon {unit}, avant remise, moyenne des achats du mois.")


st.title("Prix et inflation")
st.caption(
    "Chaque produit est comparé à lui-même, sur tout l'historique : les filtres de période et "
    "de canal ne s'appliquent pas ici."
)
by_month = mart("mart_inflation").sort_values("year_month")
by_quarter = mart("mart_price_index").sort_values("quarter_start")
if by_month.empty:
    st.info("L'inflation sur 12 mois demande deux ans d'achats complets.")
else:
    headline(by_month)
    if len(by_month) > 1:
        rolling(by_month)
if len(by_quarter) > 1:
    level(by_quarter)
movers()
one_product()
