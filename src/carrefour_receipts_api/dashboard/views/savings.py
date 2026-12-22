"""Savings: checkout discounts and the loyalty wallet, without hiding what is unknown."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from carrefour_receipts_api.dashboard.components import (
    Tile,
    bar_width,
    euro,
    faded,
    figure,
    horizontal_bars,
    month_axis,
    month_name,
    month_ranges,
    percent,
    show,
    theme,
    tiles,
)
from carrefour_receipts_api.dashboard.data import Scope, mart, scope

SOURCES = {
    "operations": "Historique Carrefour",
    "operations_empty": "Historique Carrefour, aucune opération",
    "receipts": "Reconstitué depuis les tickets",
    "unknown": "Inconnu",
}
PAYMENTS = {
    "bank_card": "Carte bancaire",
    "pass_card": "Carte PASS",
    "gift_voucher": "Bons d'achat",
    "loyalty_wallet": "Cagnotte fidélité",
    "meal_voucher": "Titres restaurant",
    "discount_voucher": "Bons de réduction",
    "carrefour_epay": "Carrefour ePay",
    "cash": "Espèces",
    "refund": "Remboursements",
    "other": "Autres",
}

VOUCHER_SETTING = "GIFT_VOUCHER_DISCOUNT_PERCENT"


def _voucher_discount() -> float:
    return float(mart("dim_settings")["gift_voucher_discount"].iloc[0])


def _history_note(months: pd.DataFrame) -> tuple[str | None, str]:
    """What the Carrefour history counts as spent, when it differs from the payments.

    Compared on the months it covers only: the others have no history to disagree with.
    Returns the note, and what the tooltip must add.
    """
    covered = months[months["loyalty_burned_history"].notna()]
    history = covered["loyalty_burned_history"].sum()
    if covered.empty or abs(history - covered["loyalty_burned"].sum()) < 0.5:
        return None, ""
    extra = " L'historique Carrefour, indiqué en dessous, peut oublier des dépenses."
    if len(covered) < len(months):
        extra += f" Il ne couvre que {len(covered)} mois sur {len(months)}."
    return f"Historique : {euro(history)}", extra


def key_figures(months: pd.DataFrame) -> None:
    shelf, discount = months["shelf_spend"].sum(), months["immediate_discount"].sum()
    spent, earned = months["loyalty_burned"].sum(), months["loyalty_earned"].sum()
    vouchers, coupons = months["voucher_saving"].sum(), months["coupon_discount"].sum()
    history_note, history_help = _history_note(months)
    unknown = int(months["loyalty_earned"].isna().sum())
    known = len(months) - unknown
    tiles(
        Tile(
            "Remise réelle",
            percent((discount + spent + vouchers) / shelf if shelf else None, 1),
            "Remises en caisse, cagnotte dépensée et bons d'achat à prix réduit, rapportés au "
            "prix rayon.",
        ),
        Tile(
            "Remises en caisse",
            euro(discount),
            "Promotions sur les articles et coupons de caisse, qui ne désignent aucun article.",
            note=f"Coupons : {euro(coupons)}" if coupons else None,
        ),
        Tile(
            "Cagnotte dépensée",
            euro(spent),
            "Lue dans les paiements : connue pour tous les mois." + history_help,
            note=history_note,
        ),
        *(
            [
                Tile(
                    "Bons d'achat",
                    euro(vouchers),
                    f"Achetés {percent(_voucher_discount(), 1)} sous leur valeur (réglage "
                    f"`{VOUCHER_SETTING}`), pour {euro(months['voucher_payment'].sum())} de bons.",
                )
            ]
            if vouchers
            else []
        ),
        Tile(
            "Cagnotte gagnée",
            euro(earned if known else None),
            "Les mois inconnus ne sont pas comptés : le vrai total est plus élevé."
            if unknown
            else "Une promesse tant qu'elle n'est pas dépensée.",
            note=f"{known} mois sur {len(months)}" if unknown else None,
        ),
    )


def loyalty(months: pd.DataFrame) -> None:
    st.subheader("Cagnotte gagnée par mois")
    by_source = {
        source: months.loc[months["loyalty_coverage"] == source, "year_month"].tolist()
        for source in SOURCES
    }
    exact = by_source["operations"] + by_source["operations_empty"]
    sentences = []
    if exact:
        sentences.append(f"**Historique Carrefour**, exact : {month_ranges(exact)}.")
    if by_source["receipts"]:
        sentences.append(
            f"**Reconstitué depuis les tickets** : {month_ranges(by_source['receipts'])}. "
            + _measured_gap()
        )
    if by_source["unknown"]:
        sentences.append(
            f"**Inconnu** : {month_ranges(by_source['unknown'])}. Aucune source ne dit ce qui a "
            "été gagné ; ces mois sont hachurés et exclus des totaux, jamais comptés à zéro."
        )
    st.markdown("\n".join(f"- {sentence}" for sentence in sentences))

    colors, all_months = theme(), months["year_month"].tolist()
    width = bar_width(len(all_months))
    top = max(months["loyalty_earned"].max(), 1) if months["loyalty_earned"].notna().any() else 1
    fig = figure(unit="€", legend=True)
    styles = {
        "operations": colors.series[0],
        "receipts": faded(colors.series[0], 0.45),
    }
    for source, color in styles.items():
        part = months[months["loyalty_coverage"] == source]
        fig.add_bar(
            name=SOURCES[source],
            x=part["year_month"],
            y=part["loyalty_earned"],
            width=width,
            marker={"color": color},
            customdata=part["year_month"].map(month_name),
            hovertemplate="<b>%{y:,.2f} €</b><br>%{customdata}<extra></extra>",
        )
    if by_source["unknown"]:
        fig.add_bar(
            name=SOURCES["unknown"],
            x=by_source["unknown"],
            y=[1.08 * top] * len(by_source["unknown"]),
            width=1.0,
            marker={
                "color": "rgba(0,0,0,0)",
                "cornerradius": 0,
                "pattern": {
                    "shape": "/",
                    "size": 7,
                    "solidity": 0.12,
                    "fgcolor": colors.context,
                    "fillmode": "overlay",
                },
            },
            customdata=[month_name(month) for month in by_source["unknown"]],
            hovertemplate="<b>Inconnu</b><br>%{customdata}<extra></extra>",
        )
    for month in by_source["operations_empty"]:  # a true zero, unlike a hatched month
        fig.add_annotation(x=month, y=0, text=euro(0), showarrow=False, yshift=9, font={"size": 11})
    fig.update_layout(barmode="overlay")
    fig.update_yaxes(range=[0, 1.08 * top])
    month_axis(fig, all_months)
    show(
        fig,
        pd.DataFrame(
            {
                "Mois": months["year_month"].map(month_name),
                "Source": months["loyalty_coverage"].map(SOURCES),
                "Gagné": months["loyalty_earned"],
                "Dépensé": months["loyalty_burned"],
                "Dépensé selon l'historique": months["loyalty_burned_history"],
            }
        ),
        "savings-loyalty",
        {"Gagné": "price", "Dépensé": "price", "Dépensé selon l'historique": "price"},
    )


def _measured_gap() -> str:
    """How far the receipts are from the history, on the months where both exist."""
    both = Scope("0000-00", "9999-99").rows("mart_loyalty_coverage").dropna(subset=["earned_gap"])
    if both.empty:
        return ""
    gap, total = both["earned_gap"].sum(), both["earned_amount"].sum()
    return (
        f"Sur les {len(both)} mois où les deux sources existent, les tickets manquent "
        f"{euro(gap)} sur {euro(total)} : les bonus sans ticket de caisse."
    )


def discounts(months: pd.DataFrame) -> None:
    st.subheader("Ce qui a été économisé")
    colors, all_months = theme(), months["year_month"].tolist()
    fig = figure(unit="€", hover="x unified", legend=True)
    series = {
        "Promotions": ("promotion_discount", colors.series[0]),
        "Coupons de caisse": ("coupon_discount", colors.series[3]),
        "Cagnotte dépensée": ("loyalty_burned", colors.series[1]),
        "Bons d'achat à prix réduit": ("voucher_saving", colors.series[2]),
    }
    if not _voucher_discount():
        series.popitem()
    for name, (column, color) in series.items():
        fig.add_bar(
            name=name,
            x=months["year_month"],
            y=months[column],
            width=bar_width(len(all_months)),
            marker={"color": color, "line": {"color": colors.surface, "width": 1}},
            hovertemplate="%{y:,.0f} €",
        )
    fig.update_layout(barmode="stack")
    month_axis(fig, all_months)
    saved = months[[column for column, _ in series.values()]]
    rate = saved.sum(axis=1) / months["shelf_spend"]
    show(
        fig,
        pd.DataFrame(
            {
                "Mois": months["year_month"].map(month_name),
                "Prix rayon": months["shelf_spend"],
                **{name: months[column] for name, (column, _) in series.items()},
                "Remise réelle": rate.where(months["shelf_spend"] > 0),
            }
        ),
        "savings-discounts",
        {**dict.fromkeys(["Prix rayon", *series], "euro"), "Remise réelle": "percent"},
    )


def programmes(period: Scope) -> None:
    st.markdown("**D'où vient la cagnotte**")
    detail = period.rows("mart_loyalty_programmes")
    if detail.empty:
        st.caption("Les tickets de cette période ne détaillent pas la cagnotte par programme.")
        return
    earned = detail.groupby("reward_programme")["earned_amount"].sum()
    earned = earned.sort_values(ascending=False)
    top = earned.head(8)
    show(
        horizontal_bars(top.index.tolist(), top.tolist(), [euro(value) for value in top]),
        earned.reset_index().rename(
            columns={"reward_programme": "Programme", "earned_amount": "Gagné"}
        ),
        "savings-programmes",
        {"Gagné": "price"},
    )
    if (since := detail["year_month"].min()) > period.first:
        st.caption(f"Les tickets ne donnent ce détail que depuis {month_name(since)}.")


def payments(period: Scope) -> None:
    st.markdown("**Comment les achats sont payés**")
    paid = mart("fct_payments")
    month = pd.to_datetime(paid["purchase_date"]).dt.strftime("%Y-%m")
    paid = paid[month.between(period.first, period.last)]
    if paid.empty:
        st.caption("Aucun paiement sur cette période.")
        return
    amounts = paid.groupby("payment_method")["payment_amount"].sum().sort_values(ascending=False)
    received = amounts[amounts > 0]
    show(
        horizontal_bars(
            [PAYMENTS[method] for method in received.index],
            received.tolist(),
            [euro(value) for value in received],
            hover=[f"{euro(v)} ({percent(v / received.sum(), 1)})" for v in received],
        ),
        pd.DataFrame(
            {
                "Moyen": [PAYMENTS[method] for method in amounts.index],
                "Montant": amounts.to_numpy(),
            }
        ),
        "savings-payments",
        {"Montant": "euro"},
    )
    if amounts.get("gift_voucher", 0) > 0 and not _voucher_discount():
        st.caption(
            "Des bons d'achat achetés avec une réduction (comité d'entreprise, par exemple) "
            "sont une économie de plus, invisible dans les tickets. Pour la compter : "
            f"`{VOUCHER_SETTING}` dans `.env`, puis `make dbt`."
        )


selected = scope()
overview = selected.rows("mart_monthly_overview").sort_values("year_month")
st.title("Fidélité et économies")
both_channels = Scope(selected.first, selected.last)
st.caption(both_channels.label.capitalize())
if selected.channel:
    st.caption("La cagnotte est commune au magasin et au Drive : ici, les deux sont comptés.")
key_figures(overview)
loyalty(overview)
discounts(overview)
left, right = st.columns(2, gap="large")
with left:
    programmes(selected)
with right:
    payments(both_channels)
