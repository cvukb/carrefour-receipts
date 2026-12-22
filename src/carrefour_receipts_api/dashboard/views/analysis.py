"""Financial analysis: why the spending changed, shopping habits, and where it is heading."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from carrefour_receipts_api.dashboard.components import (
    CHANNEL_LABELS,
    MISSING,
    WEEKDAYS_FR,
    Tile,
    bar_width,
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
from carrefour_receipts_api.dashboard.data import Scope, mart, scope, subcategory_labels

EFFECTS = {
    "price": ("Prix", "Les mêmes produits, plus ou moins chers en rayon"),
    "quantity": ("Quantité", "Plus ou moins d'articles"),
    "assortment": ("Choix", "Des articles plus ou moins chers dans la même famille"),
    "discount": ("Remises", "Moins (+) ou plus (−) de remises en caisse sur les articles"),
    "other": ("Coupons et divers", "Coupons, codes promo : non rattachés à un article"),
}
METHODS = {
    "mean_3m": "moyenne des 3 derniers mois",
    "mean_6m": "moyenne des 6 derniers mois",
    "mean_12m": "moyenne des 12 derniers mois",
    "seasonal": "moyenne sur 12 mois, corrigée de la saison",
}


def spending_change() -> None:
    st.header("Pourquoi la dépense change")
    changes = mart("mart_spend_change")
    if changes.empty:
        st.info("Il faut deux ans d'achats complets pour comparer une année à la précédente.")
        return
    ends = sorted(changes["window_month"].unique(), reverse=True)
    end = st.selectbox(
        "12 mois se terminant en", ends, format_func=month_name, width=240, key="window"
    )
    window = changes[changes["window_month"] == end]
    now, before = window["total_now"].iloc[0], window["total_before"].iloc[0]
    effects = window.groupby("effect")["amount"].sum().reindex(EFFECTS, fill_value=0.0)
    main = effects.abs().idxmax()
    st.markdown(
        f"**{euro(now)}** payés sur ces 12 mois, contre {euro(before)} les 12 précédents : "
        f"**{signed(euro(now - before))}** ({signed(percent(now / before - 1))}). "
        f"Premier facteur : {EFFECTS[main][0].lower()} ({signed(euro(effects[main]))})."
    )
    left, right = st.columns([1.2, 1], gap="large")
    with left:
        st.markdown("**De l'année précédente à celle-ci**")
        _waterfall(before, now, effects)
    with right:
        st.markdown("**Les familles qui expliquent le plus**")
        _families(window)
    st.caption(
        "Les effets s'additionnent exactement. L'effet prix ne porte que sur les produits "
        f"retrouvés d'une année à l'autre ({percent(window['price_coverage'].iloc[0])} de la "
        "dépense) : si un libellé change en caisse, sa hausse de prix compte dans « Choix »."
    )


def _waterfall(before: float, now: float, effects: pd.Series) -> None:
    colors = theme()
    names = ["Avant", *(EFFECTS[e][0] for e in effects.index), "Après"]
    levels = [before]
    for amount in effects:
        levels.append(levels[-1] + amount)
    fig = figure(height=360, unit="€")
    fig.add_bar(
        x=[names[0], names[-1]],
        y=[before, now],
        width=0.5,
        marker={"color": colors.context},
        hovertext=[euro(before), euro(now)],
        hovertemplate="<b>%{hovertext}</b><br>%{x}<extra></extra>",
    )
    fig.add_bar(
        x=names[1:-1],
        base=levels[:-1],
        y=effects.tolist(),
        width=0.5,
        marker={"color": [colors.up if amount > 0 else colors.down for amount in effects]},
        customdata=[EFFECTS[effect][1] for effect in effects.index],
        hovertext=[signed(euro(amount)) for amount in effects],
        hovertemplate="<b>%{hovertext}</b><br>%{customdata}<extra></extra>",
    )
    tips = [before, *(max(pair) for pair in zip(levels, levels[1:], strict=False)), now]
    texts = [euro(before), *(signed(euro(amount)) for amount in effects), euro(now)]
    for name, tip, text in zip(names, tips, texts, strict=True):
        fig.add_annotation(
            x=name,
            y=tip,
            text=text,
            showarrow=False,
            yshift=12,
            font={"color": colors.ink, "size": 12},
        )
    fig.update_layout(barmode="overlay")
    fig.update_xaxes(
        type="category",
        categoryorder="array",
        categoryarray=names,
        tickvals=names,
        ticktext=[name.replace(" ", "<br>", 1) for name in names],
        tickangle=0,
    )
    fig.update_yaxes(range=[0, 1.12 * max(before, now, *levels)])
    show(
        fig,
        pd.DataFrame(
            {
                "Effet": [EFFECTS[e][0] for e in effects.index],
                "Montant": effects.to_numpy(),
                "Ce que cela veut dire": [EFFECTS[e][1] for e in effects.index],
            }
        ),
        "analysis-waterfall",
        {"Montant": "euro"},
    )


def _families(window: pd.DataFrame) -> None:
    labels, colors = subcategory_labels(), theme()
    families = window[window["effect"] != "other"].copy()
    families["Famille"] = families["subcategory"].map(labels).fillna("Non classé")
    families["Effet"] = families["effect"].map(lambda effect: EFFECTS[effect][0])
    data = families.pivot_table(
        index="Famille", columns="Effet", values="amount", aggfunc="sum", fill_value=0.0
    )
    data.insert(0, "Total", data.sum(axis=1))
    data = data.loc[data["Total"].abs().sort_values(ascending=False).index]
    top = data["Total"].head(10).sort_values(ascending=False)
    show(
        horizontal_bars(
            top.index.tolist(),
            top.tolist(),
            [signed(euro(value)) for value in top],
            colors=[colors.up if value > 0 else colors.down for value in top],
        ),
        data.reset_index(),
        "analysis-families",
        dict.fromkeys(data.columns, "euro"),
    )


def habits(period: Scope) -> None:
    st.header("Habitudes d'achat")
    st.caption(period.label.capitalize())
    trips = period.rows("int_purchases")
    trips = trips[~trips["is_return"]].copy()
    if trips.empty:
        st.info("Aucun achat sur cette période.")
        return
    months = len(period.months())
    day = pd.to_datetime(trips["purchase_date"])
    gaps = day.drop_duplicates().sort_values().diff().dt.days.dropna()
    share_top = trips["total_paid"].nlargest(max(1, len(trips) // 10)).sum()
    tiles(
        Tile("Achats par mois", number(len(trips) / months, 1)),
        Tile(
            "Entre deux achats",
            f"{number(gaps.median())} jours" if len(gaps) else MISSING,
            "Écart médian entre deux jours d'achat.",
        ),
        Tile(
            "Panier médian",
            euro(trips["total_paid"].median(), 2),
            "La moitié des achats coûte moins, l'autre moitié plus.",
        ),
        Tile(
            "Poids des gros paniers",
            percent(share_top / trips["total_paid"].sum()),
            "Part de la dépense faite pendant les 10 % d'achats les plus chers.",
        ),
    )
    left, right = st.columns(2, gap="large")
    with left:
        st.markdown("**Dépense par jour de la semaine**")
        weekday = trips.groupby(day.dt.day_of_week)["total_paid"].agg(["sum", "size", "mean"])
        weekday = weekday.reindex(range(7), fill_value=0)
        fig = figure(height=280, unit="€")
        fig.add_bar(
            x=[f"{name[:3]}." for name in WEEKDAYS_FR],
            y=weekday["sum"],
            width=0.4,
            marker={"color": theme().series[0]},
            customdata=[
                f"{name.capitalize()} : {number(row['size'])} achats, "
                f"{euro(row['mean'], 2)} en moyenne"
                for name, (_, row) in zip(WEEKDAYS_FR, weekday.iterrows(), strict=True)
            ],
            hovertemplate="<b>%{y:,.0f} €</b><br>%{customdata}<extra></extra>",
        )
        show(
            fig,
            pd.DataFrame(
                {
                    "Jour": [name.capitalize() for name in WEEKDAYS_FR],
                    "Payé": weekday["sum"].to_numpy(),
                    "Achats": weekday["size"].to_numpy(),
                    "Panier moyen": weekday["mean"].to_numpy(),
                }
            ),
            "analysis-weekdays",
            {"Payé": "euro", "Panier moyen": "price"},
        )
    with right:
        st.markdown("**Dépense par lieu**")
        place = trips["store_name"].fillna(trips["channel"].map(CHANNEL_LABELS))
        places = trips.groupby(place)["total_paid"].agg(["sum", "size", "mean"])
        places = places.sort_values("sum", ascending=False)
        top = places.head(8)
        show(
            horizontal_bars(
                top.index.tolist(),
                top["sum"].tolist(),
                [euro(value) for value in top["sum"]],
                hover=[
                    f"{euro(row['sum'])} · {number(row['size'])} achats · "
                    f"{euro(row['mean'], 2)} en moyenne"
                    for _, row in top.iterrows()
                ],
            ),
            places.reset_index(names="Lieu").rename(
                columns={"sum": "Payé", "size": "Achats", "mean": "Panier moyen"}
            ),
            "analysis-places",
            {"Payé": "euro", "Panier moyen": "price"},
        )


def forecast() -> None:
    st.header("Projection")
    expected = mart("mart_spend_forecast").sort_values("horizon")
    if expected.empty:
        st.info("Pas encore assez de mois complets pour une projection.")
        return
    overview = mart("mart_monthly_overview").sort_values("year_month")
    past = overview[overview["is_complete"]].tail(12)
    current = expected[expected["horizon"] == 0]
    ahead = expected[expected["horizon"] > 0]
    if len(current):
        row = current.iloc[0]
        st.markdown(
            f"**{month_name(row['year_month']).capitalize()}** : {euro(row['spent_so_far'])} payés "
            f"au {row['as_of'].day}, environ **{euro(row['expected'])}** attendus en fin de mois"
            + (
                f" (entre {euro(row['low'])} et {euro(row['high'])})."
                if row["high"] > row["low"]
                else "."
            )
        )
    colors = theme()
    months = [*past["year_month"], *expected["year_month"]]
    fig = figure(height=320, unit="€", hover="x unified", legend=True)
    fig.add_bar(
        name="Payé",
        x=past["year_month"],
        y=past["total_paid"],
        width=bar_width(len(months)),
        marker={"color": colors.series[0]},
        hovertemplate="%{y:,.0f} €",
    )
    fig.add_bar(
        name="Attendu (barre : 8 chances sur 10)",
        x=expected["year_month"],
        y=expected["expected"],
        width=bar_width(len(months)),
        marker={"color": faded(colors.series[0], 0.35)},
        error_y={
            "type": "data",
            "symmetric": False,
            "array": expected["high"] - expected["expected"],
            "arrayminus": expected["expected"] - expected["low"],
            "color": colors.muted,
            "thickness": 1.5,
            "width": 6,
        },
        customdata=[
            f"entre {euro(low)} et {euro(high)}"
            for low, high in zip(expected["low"], expected["high"], strict=True)
        ],
        hovertemplate="%{y:,.0f} €, %{customdata}",
    )
    month_axis(fig, months)
    show(
        fig,
        pd.DataFrame(
            {
                "Mois": expected["year_month"].map(month_name),
                "Attendu": expected["expected"],
                "Bas": expected["low"],
                "Haut": expected["high"],
                "Erreur habituelle": expected["typical_error"],
            }
        ),
        "analysis-forecast",
        dict.fromkeys(["Attendu", "Bas", "Haut", "Erreur habituelle"], "euro"),
    )
    if len(ahead):
        first = ahead.iloc[0]
        st.caption(
            f"Méthode retenue pour les mois suivants : {METHODS[first['method']]}. C'est celle qui "
            f"s'est le moins trompée sur les {first['replays']} derniers mois rejoués, de "
            f"{euro(first['typical_error'])} en moyenne : l'intervalle vient de ces erreurs. "
            "Projection depuis le dernier achat connu, magasin et Drive ensemble."
        )


st.title("Analyse financière")
spending_change()
habits(scope())
forecast()
