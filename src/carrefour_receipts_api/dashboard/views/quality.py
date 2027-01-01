"""Data quality: what the figures of the other pages rest on, and what is missing."""

from __future__ import annotations

from datetime import date

import pandas as pd
import streamlit as st

from carrefour_receipts_api.dashboard.components import (
    CHANNEL_LABELS,
    Tile,
    euro,
    month_ranges,
    number,
    percent,
    stale_warning,
    table,
    tiles,
)
from carrefour_receipts_api.dashboard.data import mart

CLASSIFIED_BY = {
    "local": "Fichier de décisions (`make classify`, puis vos corrections)",
    "keyword": "Mots-clés génériques",
    "vat": "TVA seule : rayon deviné, famille inconnue",
}


def coverage() -> None:
    lines = mart("int_purchase_lines")
    food = lines[lines["category"] == "food"]
    spend = food["total_price"].sum()
    checks, prices = mart("mart_purchase_reconciliation"), mart("mart_spend_change")
    loyalty = mart("mart_loyalty_coverage")
    known = (loyalty["coverage"] != "unknown").sum()
    measured = food.loc[food["net_grams"].notna() | food["net_ml"].notna(), "total_price"].sum()
    classified = food.loc[food["subcategory"].notna(), "total_price"].sum()
    tiles(
        Tile(
            "Achats justes",
            percent(checks["is_reconciled"].mean(), 1),
            "Articles moins remises, égaux au montant payé au centime près.",
        ),
        Tile(
            "Aliments classés",
            percent(classified / spend if spend else None, 1),
            "Part de la dépense alimentaire dont la famille de produits est connue.",
        ),
        Tile(
            "Poids connu",
            percent(measured / spend if spend else None),
            "Part de la dépense alimentaire pesée en caisse, ou dont le libellé donne le poids "
            "ou le volume.",
        ),
        Tile(
            "Mois de fidélité",
            f"{number(known)} sur {number(len(loyalty))}",
            "Mois dont la cagnotte gagnée est connue. Le reste est affiché « inconnu », "
            "jamais zéro.",
        ),
        Tile(
            "Prix comparables",
            percent(
                prices.sort_values("window_month")["price_coverage"].iloc[-1]
                if len(prices)
                else None
            ),
            "Part de la dépense dont le produit se retrouve d'une année à l'autre.",
        ),
    )


def reconciliation() -> None:
    st.subheader("Achats qui ne tombent pas juste")
    checks = mart("mart_purchase_reconciliation")
    wrong = checks[~checks["is_reconciled"]].copy()
    if wrong.empty:
        st.success("Chaque achat est égal à ses articles moins ses remises, au centime près.")
        return
    st.markdown(
        f"{number(len(wrong))} achats sur {number(len(checks))}, pour un écart total de "
        f"{euro(wrong['gap'].abs().sum(), 2)}. Sur le Drive, l'écart vient des articles pesés, "
        "des remboursements ou d'un code promo refusé."
    )
    wrong = wrong.sort_values("gap", key=abs, ascending=False)
    table(
        pd.DataFrame(
            {
                "Date": wrong["purchase_date"],
                "Canal": wrong["channel"].map(CHANNEL_LABELS),
                "Achat": wrong["purchase_id"],
                "Attendu": wrong["total_paid"] - wrong["gap"],
                "Payé": wrong["total_paid"],
                "Écart": wrong["gap"],
            }
        ),
        {"Date": "date", "Attendu": "price", "Payé": "price", "Écart": "price"},
    )


def classification() -> None:
    st.subheader("Classement des produits")
    lines, products = mart("int_purchase_lines"), mart("dim_products")
    spend = lines.groupby("product_label")["total_price"].sum()
    products = products.assign(spend=products["product_label"].map(spend).fillna(0.0))
    by_source = products.groupby("classified_by")["spend"].agg(["size", "sum"])
    st.markdown(
        "\n".join(
            f"- {CLASSIFIED_BY[str(source)]} : {number(row['size'])} libellés, {euro(row['sum'])}"
            for source, row in by_source.iterrows()
        )
    )
    missing = products[products["subcategory"].isna() & (products["spend"] > 0)]
    if missing.empty:
        return
    missing = missing.sort_values("spend", ascending=False)
    st.markdown(
        f"{number(len(missing))} libellés sans famille. Pour les classer : `make classify`, ou "
        "une ligne à la main dans `data/product_labels.csv`, puis `make dbt`."
    )
    table(
        pd.DataFrame(
            {
                "Libellé": missing["product_label"],
                "TVA": missing["vat_percentage"],
                "Payé": missing["spend"],
            }
        ),
        {"Payé": "price"},
    )


def history() -> None:
    st.subheader("Ce que couvrent les données")
    purchases, spine = mart("int_purchases"), mart("dim_month_spine")
    loyalty = mart("mart_loyalty_coverage")
    unknown = loyalty.loc[loyalty["coverage"] == "unknown", "year_month"].tolist()
    empty = sorted(set(spine["year_month"]) - set(purchases["year_month"]))
    partial = spine.loc[~spine["is_complete"], "year_month"].tolist()
    facts = [
        f"{number((purchases['channel'] == channel).sum())} achats en {name.lower()}"
        if channel == "store"
        else f"{number((purchases['channel'] == channel).sum())} commandes {name}"
        for channel, name in CHANNEL_LABELS.items()
        if (purchases["channel"] == channel).any()
    ]
    last = pd.to_datetime(purchases["purchase_date"]).max()
    if pd.notna(last):
        facts.append(f"dernier achat chargé : {last:%d/%m/%Y}")
        if warning := stale_warning(last.date(), date.today()):
            st.warning(warning)
    if partial:
        facts.append(f"mois vus en partie, écartés des comparaisons : {month_ranges(partial)}")
    if empty:
        facts.append(f"mois sans aucun achat : {month_ranges(empty)}")
    if unknown:
        facts.append(
            f"cagnotte gagnée inconnue : {month_ranges(unknown)}. Carrefour ne garde qu'un an "
            "d'historique : extraire au moins une fois par an évite un nouveau trou"
        )
    st.markdown("\n".join(f"- {fact[0].upper()}{fact[1:]}." for fact in facts))


st.title("Qualité des données")
st.caption("Tout l'historique : les filtres ne s'appliquent pas ici.")
coverage()
history()
reconciliation()
classification()
