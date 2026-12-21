"""Overview: what was spent over the period, on what, and the months that stand out."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from carrefour_receipts_api.dashboard.components import (
    CATEGORY_LABELS,
    Tile,
    bar_width,
    category_colors,
    euro,
    figure,
    horizontal_bars,
    month_axis,
    month_name,
    number,
    percent,
    show,
    signed,
    table,
    theme,
    tiles,
)
from carrefour_receipts_api.dashboard.data import Scope, mart, scope, subcategory_labels


def _figures(period: Scope) -> dict[str, float]:
    purchases = period.rows("int_purchases")
    trips = purchases[~purchases["is_return"]]
    paid, saved = purchases["total_paid"].sum(), purchases["immediate_discount"].sum()
    return {
        "paid": paid,
        "trips": len(trips),
        "basket": trips["total_paid"].mean() if len(trips) else float("nan"),
        "discount": saved,
        "discount_rate": saved / (paid + saved) if paid + saved else float("nan"),
    }


def _change(now: float, before: float) -> str | None:
    return signed(percent(now / before - 1)) if before else None


def key_figures(period: Scope) -> None:
    now, previous = _figures(period), period.before()
    before = _figures(previous) if previous else dict.fromkeys(now, 0.0)
    compared = f"Par rapport à : {previous.label}." if previous else None
    tiles(
        Tile(
            "Total payé",
            euro(now["paid"]),
            compared,
            _change(now["paid"], before["paid"]),
            "inverse",
        ),
        Tile(
            "Panier moyen",
            euro(now["basket"], 2),
            "Montant payé par achat, remboursements exclus.",
            _change(now["basket"], before["basket"]),
            "inverse",
        ),
        Tile("Achats", number(now["trips"]), compared, _change(now["trips"], before["trips"])),
        Tile(
            "Remises en caisse",
            f"{euro(now['discount'])} ({percent(now['discount_rate'])})",
            "Part du prix rayon jamais payée. La cagnotte est à part : voir la page Fidélité "
            "et économies.",
            f"{signed(number(100 * (now['discount_rate'] - before['discount_rate']), 1))} pt"
            if previous
            else None,
            "normal",
        ),
    )
    if previous:
        st.caption(f"Évolutions par rapport à : {previous.label}.")


def monthly_spending(period: Scope) -> None:
    st.subheader("Dépense par mois")
    spine = period.months()
    months = spine["year_month"].tolist()
    paid = period.rows("int_purchases").groupby("year_month")["total_paid"].sum()
    everything = Scope("0000-00", "9999-99", period.channel).rows("int_purchases")
    history = (
        everything.groupby("year_month")["total_paid"]
        .sum()
        .reindex(mart("dim_month_spine")["year_month"].sort_values(), fill_value=0.0)
    )
    data = spine[["year_month", "is_complete"]].assign(
        total=paid.reindex(months, fill_value=0.0).to_numpy(),
        average=history.rolling(6, min_periods=6).mean().reindex(months).to_numpy(),
    )
    colors = theme()
    fig = figure(unit="€", hover="x unified", legend=True)
    fig.add_bar(
        name="Payé",
        x=data["year_month"],
        y=data["total"],
        width=bar_width(len(data)),
        marker={
            "color": colors.series[0],
            "opacity": [1.0 if complete else 0.45 for complete in data["is_complete"]],
        },
        hovertemplate="%{y:,.0f} €",
    )
    fig.add_scatter(
        name="Moyenne sur 6 mois",
        x=data["year_month"],
        y=data["average"],
        mode="lines",
        line={"color": colors.muted, "width": 2},
        hovertemplate="%{y:,.0f} €",
    )
    unusual = mart("mart_unusual_months")
    flagged = unusual[unusual["is_unusual"] & unusual["year_month"].isin(months)]
    if period.channel is None and len(flagged):  # the flag is computed on both channels together
        fig.add_scatter(
            name="Mois atypique",
            x=flagged["year_month"],
            y=flagged["total_paid"] + 0.04 * data["total"].max(),
            mode="markers",
            marker={"symbol": "diamond", "size": 9, "color": colors.ink},
            hoverinfo="skip",
        )
    month_axis(fig, months)
    show(
        fig,
        pd.DataFrame(
            {
                "Mois": data["year_month"].map(month_name),
                "Payé": data["total"],
                "Moyenne sur 6 mois": data["average"],
                "Mois complet": data["is_complete"],
            }
        ),
        "overview-months",
        {"Payé": "euro", "Moyenne sur 6 mois": "euro"},
    )
    if not data["is_complete"].all():
        partial = ", ".join(data.loc[~data["is_complete"], "year_month"].map(month_name))
        st.caption(f"Barres estompées : mois vus en partie seulement ({partial}).")
    if period.channel is None and len(flagged):
        labels = subcategory_labels()
        reasons = [
            f"**{month_name(str(row.year_month))}** : {euro(row.total_paid)} au lieu de "
            f"{euro(row.usual_spend)} d'habitude ; plus gros écart : "
            f"{labels.get(str(row.main_subcategory), 'non classé').lower()} "
            f"({signed(euro(row.main_excess))})"
            for row in flagged.itertuples()
        ]
        st.markdown("Mois atypiques :\n" + "\n".join(f"- {reason}" for reason in reasons))


def spending_by_category(period: Scope) -> None:
    st.subheader("Où va l'argent")
    lines = period.rows("int_purchase_lines")
    if lines.empty:
        st.info("Aucun article sur cette période.")
        return
    colors, labels = category_colors(), subcategory_labels()
    spend = (
        lines.groupby(["category", "subcategory"], dropna=False)["total_after_discount"]
        .sum()
        .reset_index(name="spend")
        .sort_values("spend", ascending=False)
    )
    total = spend["spend"].sum()
    spend["label"] = spend["subcategory"].map(labels).fillna("Non classé")
    spend["share"] = spend["spend"] / total
    left, right = st.columns([1, 1.4], gap="large")
    with left:
        st.markdown("**Par rayon**")
        by_category = (
            spend.groupby("category")["spend"].sum().reindex(list(CATEGORY_LABELS)).dropna()
        )
        by_category = by_category.sort_values(ascending=False)
        shares = by_category / total
        show(
            horizontal_bars(
                [CATEGORY_LABELS[c] for c in by_category.index],
                by_category.tolist(),
                [percent(share) for share in shares],
                colors=[colors[c] for c in by_category.index],
                hover=[
                    f"{euro(v)} ({percent(s, 1)})" for v, s in zip(by_category, shares, strict=True)
                ],
            ),
            pd.DataFrame(
                {
                    "Rayon": [CATEGORY_LABELS[c] for c in by_category.index],
                    "Payé": by_category.to_numpy(),
                    "Part": shares.to_numpy(),
                }
            ),
            "overview-categories",
            {"Payé": "euro", "Part": "percent"},
        )
    with right:
        st.markdown("**Les 12 premières familles de produits**")
        top = spend.head(12)
        show(
            horizontal_bars(
                top["label"].tolist(),
                top["spend"].tolist(),
                [euro(value) for value in top["spend"]],
                colors=[colors.get(c, theme().context) for c in top["category"]],
                hover=[
                    f"{euro(v)} ({percent(s, 1)})"
                    for v, s in zip(top["spend"], top["share"], strict=True)
                ],
            ),
            pd.DataFrame(
                {
                    "Famille": spend["label"],
                    "Rayon": spend["category"].map(CATEGORY_LABELS),
                    "Payé": spend["spend"],
                    "Part": spend["share"],
                }
            ),
            "overview-subcategories",
            {"Payé": "euro", "Part": "percent"},
        )
    st.caption(
        "Montants payés après remise en caisse ; les coupons, non rattachés à un article, "
        "n'y sont pas déduits."
    )


def top_products(period: Scope) -> None:
    st.subheader("Les produits qui pèsent le plus")
    lines = period.rows("int_purchase_lines")
    products = (
        lines.groupby("product_label")
        .agg(
            subcategory=("subcategory", "first"),
            spend=("total_after_discount", "sum"),
            purchases=("purchase_id", "nunique"),
        )
        .sort_values("spend", ascending=False)
        .head(20)
        .reset_index()
    )
    table(
        pd.DataFrame(
            {
                "Libellé": products["product_label"],
                "Famille": products["subcategory"].map(subcategory_labels()).fillna("Non classé"),
                "Payé": products["spend"],
                "Part": products["spend"] / lines["total_after_discount"].sum(),
                "Achats": products["purchases"],
            }
        ),
        {"Payé": "euro", "Part": "percent", "Achats": "number"},
    )


selected = scope()
st.title("Vue d'ensemble")
st.caption(selected.label.capitalize())
key_figures(selected)
monthly_spending(selected)
spending_by_category(selected)
top_products(selected)
