"""Nutrition: what the purchases bring, against the Daily Dozen and the French guidelines.

Purchases of a whole household, not what anyone ate. By default they are therefore related
to the energy bought (2,000 kcal, one day of an average adult), which needs no guess about
who shares the meals.
"""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from carrefour_receipts_api.dashboard.components import (
    Tile,
    euro,
    figure,
    horizontal_bars,
    month_axis,
    month_name,
    number,
    percent,
    show,
    theme,
    tiles,
)
from carrefour_receipts_api.dashboard.data import Scope, mart, scope

ADULT_KCAL = 2000  # European reference intake of an average adult, Regulation 1169/2011
PER_ENERGY, PER_PERSON = "Pour 2 000 kcal achetées", "Par personne du foyer et par jour"
SYSTEMS = {
    "daily_dozen": "Daily Dozen",
    "pnns": "PNNS",
    "eu_reference": "Référence européenne",
}
DIETS = {"plant": "Végétal", "animal": "Animal", "mixed": "Mixte (plats, gâteaux…)"}
PROCESSING = {
    "raw": "Brut",
    "ingredient": "Ingrédient (huile, sucre…)",
    "simple": "Peu transformé (pain, fromage…)",
    "elaborate": "Élaboré (plats, biscuits…)",
}
SHORT_UNITS = {"portions": "", "g": " g", "verres": " verre", "verres standard": " verres"}
NUTRIENTS = {
    "salt": ("Sel", "g"),
    "sugars": ("Sucres", "g"),
    "saturated_fat": ("Graisses saturées", "g"),
    "fibre": ("Fibres", "g"),
    "protein": ("Protéines", "g"),
    "energy_kcal": ("Énergie", "kcal"),
}


def _quantity(value: float) -> str:
    """Amount with the precision it deserves; a trace is not a zero."""
    if 0 < value < 0.05:
        return "< 0,1"
    return number(value, 0 if value >= 20 else 1)


def _per(period: str) -> str:
    return "par semaine" if period == "week" else "par jour"


def _household() -> float:
    return float(mart("dim_settings")["household_size"].iloc[0])


def key_figures(content: pd.DataFrame, days: int) -> None:
    food = content[content["is_nutritive"]]
    spend = food.groupby("weight_source")["spend"].sum()
    known = spend.drop("unknown", errors="ignore").sum()
    energy = food["energy_kcal"].sum()
    adults = energy / days / ADULT_KCAL
    by_diet = food.groupby("diet")["energy_kcal"].sum()
    by_processing = food.groupby("processing")["energy_kcal"].sum()
    tiles(
        Tile(
            "Achats convertis",
            percent(known / spend.sum() if spend.sum() else None),
            "Part de la dépense alimentaire dont le poids est connu ou estimé, hors eau, café, "
            "thé et alcool. Estimé : au nombre de pièces, ou d'après le prix moyen au kilo du "
            "même aliment.",
            note=f"dont {percent((known - spend.get('measured', 0)) / known)} estimés"
            if known
            else None,
        ),
        Tile(
            "Énergie achetée",
            f"{number(energy / days)} kcal/jour",
            "Alcool exclu. À raison de 2 000 kcal par jour pour un adulte moyen.",
            note=f"de quoi nourrir {number(adults, 1)} adulte{'s' if adults >= 2 else ''}",
        ),
        Tile(
            "Origine végétale",
            percent(by_diet.get("plant", 0) / energy if energy else None),
            "Part de l'énergie achetée. Le reste est animal ou mixte (plats préparés, gâteaux, "
            "sauces).",
        ),
        Tile(
            "Produits élaborés",
            percent(by_processing.get("elaborate", 0) / energy if energy else None),
            "Part de l'énergie achetée venant des biscuits, plats préparés, charcuterie, sodas, "
            "desserts… Jugé sur le type de produit, pas sur sa recette : ce n'est pas un score "
            "NOVA.",
        ),
    )


def rates(servings: pd.DataFrame, adult_days: float) -> pd.DataFrame:
    """Every measurable benchmark: amount bought per adult and day (or week), and target."""
    totals = servings.groupby(["system", "target_key"], as_index=False)[
        ["amount", "spend", "unweighed_spend"]
    ].sum()
    targets = mart("dim_nutrition_targets")
    data = targets[targets["is_measurable"]].merge(totals, on=["system", "target_key"])
    data["value"] = data["amount"] / adult_days * data["period"].map({"day": 1, "week": 7})
    # Below 1% of the group, the missing weights change nothing visible.
    is_minimum = data["unweighed_spend"] > 0.01 * data["spend"]
    data["text"] = is_minimum.map({True: "≥ ", False: ""}) + data["value"].map(_quantity)
    return data.sort_values(["system", "position"])


def _benchmark_table(data: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "Repère": data["label_fr"],
            "Achats": data["value"].round(2),
            "Cible": data["target"],
            "Sens": data["direction"].map({"min": "au moins", "max": "au plus"}),
            "Unité": data["unit_fr"] + " " + data["period"].map(_per),
            "Une portion": data["serving_fr"],
        }
    )


def _tip_labels(fig: go.Figure, x: list[float], y: list[str], texts: list[str]) -> None:
    """Values written right of both the bar and its benchmark."""
    fig.add_scatter(
        x=x,
        y=y,
        mode="text",
        text=[f"  {text}" for text in texts],
        textposition="middle right",
        textfont={"color": theme().ink, "size": 13},
        cliponaxis=False,
        showlegend=False,
        hoverinfo="skip",
    )


def daily_dozen(data: pd.DataFrame) -> None:
    st.subheader("Daily Dozen")
    st.caption(
        "La liste quotidienne du Dr Michael Greger (*How Not to Die*, NutritionFacts.org), une "
        "approche entièrement végétale parmi d'autres. Neuf groupes sur douze se lisent sur un "
        "ticket : ni les épices, ni les boissons, ni l'exercice."
    )
    rows = data[data["system"] == "daily_dozen"]
    names, colors = rows["label_fr"].tolist(), theme()
    fig = figure(height=90 + 32 * len(rows), legend=True)
    fig.add_bar(
        name="Portions achetées",
        x=rows["value"],
        y=names,
        orientation="h",
        width=0.55,
        marker={"color": colors.series[0]},
        customdata=rows["serving_fr"],
        hovertemplate="<b>%{x:,.2f} portions</b><br>%{y} : %{customdata}<extra></extra>",
    )
    fig.add_scatter(
        name="Repère",
        x=rows["target"],
        y=names,
        mode="markers",
        marker={
            "symbol": "line-ns",
            "size": 20,
            "line": {"width": 3, "color": colors.ink},
            "color": colors.ink,
        },
        hovertemplate="<b>Repère : %{x} par jour</b><br>%{y}<extra></extra>",
    )
    ends = rows[["value", "target"]].max(axis=1)
    _tip_labels(
        fig,
        ends.tolist(),
        names,
        [f"{text} sur {number(t)}" for text, t in zip(rows["text"], rows["target"], strict=True)],
    )
    fig.update_xaxes(visible=False, range=[0, 1.2 * ends.max()])
    fig.update_yaxes(autorange="reversed", showgrid=False, tickfont={"size": 13})
    show(fig, _benchmark_table(rows), "nutrition-dozen", {"Achats": "number"})


def french_guidelines(data: pd.DataFrame) -> None:
    st.subheader("Repères français (PNNS)")
    st.caption(
        "Santé publique France, mangerbouger.fr ; sucres et graisses saturées : apports de "
        "référence européens. Longueur des barres : part du repère, marqué par le trait. Lire "
        "« achats / repère », en portions sauf mention contraire."
    )
    rows = data[data["system"] != "daily_dozen"]
    for column, direction, title in zip(
        st.columns(2, gap="large"),
        ("min", "max"),
        ("**À atteindre**", "**À ne pas dépasser**"),
        strict=True,
    ):
        with column:
            st.markdown(title)
            _share_of_target(rows[rows["direction"] == direction], direction)


def _share_of_target(rows: pd.DataFrame, direction: str) -> None:
    colors, names = theme(), rows["label_fr"].tolist()
    share = rows["value"] / rows["target"]
    over = share > 1.0
    fig = figure(height=40 + 34 * len(rows))
    fig.add_bar(
        x=share,
        y=names,
        orientation="h",
        width=0.55,
        marker={
            "color": [
                colors.up if direction == "max" and beyond else colors.series[0] for beyond in over
            ]
        },
        customdata=rows["serving_fr"].fillna(""),
        hovertemplate="<b>%{x:.0%} du repère</b><br>%{y}<br>%{customdata}<extra></extra>",
    )
    fig.add_vline(x=1, line={"color": colors.ink, "width": 2})
    _tip_labels(
        fig,
        share.clip(lower=1).tolist(),
        names,
        [
            f"{text} / {number(target)}{SHORT_UNITS[unit]}{' par sem.' if period == 'week' else ''}"
            for text, target, unit, period in zip(
                rows["text"], rows["target"], rows["unit_fr"], rows["period"], strict=True
            )
        ],
    )
    fig.update_xaxes(visible=False, range=[0, 1.9 * max(share.max(), 1)])
    fig.update_yaxes(autorange="reversed", showgrid=False, tickfont={"size": 13})
    show(fig, _benchmark_table(rows), f"nutrition-{direction}", {"Achats": "number"})
    if direction == "max" and over.any():
        st.caption("En rouge : au-delà du repère.")


def composition(content: pd.DataFrame) -> None:
    st.subheader("De quoi le panier est fait")
    known = content[content["is_nutritive"] & content["energy_kcal"].notna()]
    if known["energy_kcal"].sum() <= 0:
        st.caption("Aucun poids connu sur cette période.")
        return
    for column, field, names, title in zip(
        st.columns(2, gap="large"),
        ("diet", "processing"),
        (DIETS, PROCESSING),
        ("**Végétal ou animal**", "**Brut ou transformé**"),
        strict=True,
    ):
        with column:
            st.markdown(title)
            _shares(known, field, names)


def _shares(known: pd.DataFrame, field: str, names: dict[str, str]) -> None:
    totals = known.groupby(field)[["energy_kcal", "spend"]].sum().reindex(list(names)).fillna(0)
    shares = totals / totals.sum()
    colors = theme()
    fig = figure(height=220, legend=True)
    for (key, name), color in zip(names.items(), colors.series, strict=False):
        values = [shares.loc[key, "energy_kcal"], shares.loc[key, "spend"]]
        fig.add_bar(
            name=name,
            x=values,
            y=["Énergie", "Dépense"],
            orientation="h",
            width=0.5,
            marker={"color": color, "line": {"color": colors.surface, "width": 2}},
            hovertemplate="<b>%{x:.0%}</b> " + name + "<extra>%{y}</extra>",
        )
    fig.update_layout(barmode="stack", barcornerradius=0, margin={"t": 64})
    fig.update_xaxes(visible=False, range=[0, 1])
    fig.update_yaxes(autorange="reversed", showgrid=False)
    show(
        fig,
        pd.DataFrame(
            {
                "Type": list(names.values()),
                "Part de l'énergie": shares["energy_kcal"].to_numpy(),
                "Part de la dépense": shares["spend"].to_numpy(),
            }
        ),
        f"nutrition-{field}",
        {"Part de l'énergie": "percent", "Part de la dépense": "percent"},
    )


def contributors(content: pd.DataFrame) -> None:
    st.markdown("**D'où ça vient**")
    nutrient = st.selectbox(
        "Nutriment", list(NUTRIENTS), format_func=lambda key: NUTRIENTS[key][0], key="nutrient"
    )
    label, unit = NUTRIENTS[nutrient]
    amounts = content.groupby("food_label_fr")[nutrient].sum().sort_values(ascending=False)
    total = amounts.sum()
    if total <= 0:
        st.caption("Aucun poids connu sur cette période.")
        return
    top = amounts.head(10)
    show(
        horizontal_bars(
            top.index.tolist(), (top / total).tolist(), [percent(v / total, 1) for v in top]
        ),
        pd.DataFrame(
            {
                "Aliment": amounts.index,
                f"{label} ({unit})": amounts.to_numpy(),
                "Part": (amounts / total).to_numpy(),
            }
        ),
        "nutrition-contributors",
        {f"{label} ({unit})": "number", "Part": "percent"},
    )


def serving_costs(data: pd.DataFrame, content: pd.DataFrame) -> None:
    st.markdown("**Prix d'une portion**")
    counted = data[(data["unit_fr"] == "portions") & (data["amount"] > 0)]
    counted = counted[
        (counted["system"] == "daily_dozen") | counted["target_key"].isin(["fish", "dairy"])
    ]
    if counted.empty:
        st.caption("Aucune portion comptée sur cette période.")
        return
    cost = (counted["spend"] - counted["unweighed_spend"]) / counted["amount"]
    ranked = counted.assign(cost=cost).sort_values("cost")
    group = content["dozen_group"].fillna(
        content["pnns_group"].where(content["pnns_group"].isin(["fish", "dairy"]))
    )
    portions = content["dozen_servings"].fillna(content["pnns_servings"])
    foods = (
        content.assign(group=group, portions=portions)
        .query("group.notna() and weight_source != 'unknown'")
        .groupby(["group", "food_label_fr"], as_index=False)[["spend", "portions"]]
        .sum()
        .query("portions > 0")
    )
    foods["cost"] = foods["spend"] / foods["portions"]
    names = dict(zip(counted["target_key"], counted["label_fr"], strict=True))
    show(
        horizontal_bars(
            ranked["label_fr"].tolist(),
            ranked["cost"].tolist(),
            [euro(value, 2) for value in ranked["cost"]],
            hover=[
                f"{euro(value, 2)} : {serving}"
                for value, serving in zip(ranked["cost"], ranked["serving_fr"], strict=True)
            ],
        ),
        pd.DataFrame(
            {
                "Groupe": foods["group"].map(names),
                "Aliment": foods["food_label_fr"],
                "Prix d'une portion": foods["cost"],
                "Portions achetées": foods["portions"],
            }
        ).sort_values("Prix d'une portion"),
        "nutrition-costs",
        {"Prix d'une portion": "price", "Portions achetées": "number"},
    )
    st.caption("Remises déduites. Le tableau donne le détail par aliment.")


def trend(selected: Scope, per_person: bool) -> None:
    """Rolling three months: a bag of rice or a freezer refill spreads over several weeks."""
    st.subheader("Évolution")
    targets = (
        mart("dim_nutrition_targets").query("is_measurable").set_index(["system", "target_key"])
    )
    keys = [("pnns", "fruit_veg"), *(key for key in targets.index if key != ("pnns", "fruit_veg"))]
    chosen = st.selectbox(
        "Repère",
        keys,
        format_func=lambda key: f"{targets.loc[key, 'label_fr']} ({SYSTEMS[key[0]]})",
        key="benchmark",
    )
    target = targets.loc[chosen]
    everything = Scope("0000-00", selected.last, selected.channel)
    servings, content = everything.rows("mart_food_servings"), everything.rows("mart_nutrition")
    rows = servings[(servings["system"] == chosen[0]) & (servings["target_key"] == chosen[1])]
    monthly = rows.groupby("year_month").agg(amount=("amount", "sum"), days=("days", "first"))
    monthly["energy"] = content.groupby("year_month")["energy_kcal"].sum()
    rolling = monthly.fillna(0).rolling(3).sum()
    adult_days = rolling["days"] * _household() if per_person else rolling["energy"] / ADULT_KCAL
    value = rolling["amount"] / adult_days.where(adult_days > 0)
    value = value[value.index >= selected.first] * (7 if target["period"] == "week" else 1)
    if value.notna().sum() < 2:
        st.caption("Il faut au moins quatre mois de données pour tracer une évolution.")
        return
    colors, months = theme(), value.index.tolist()
    unit = f"{target['unit_fr']} {_per(target['period'])}"
    fig = figure(hover="x")
    fig.add_scatter(
        x=months,
        y=value,
        mode="lines",
        line={"color": colors.series[0], "width": 2},
        customdata=[month_name(month) for month in months],
        hovertemplate="<b>%{y:,.1f}</b> "
        + unit
        + "<br>3 mois jusqu'à %{customdata}<extra></extra>",
    )
    bound = "au moins" if target["direction"] == "min" else "au plus"
    fig.add_hline(y=target["target"], line={"color": colors.ink, "width": 1, "dash": "dash"})
    fig.update_yaxes(range=[0, 1.15 * max(value.max(), target["target"])])
    month_axis(fig, months)
    show(
        fig,
        pd.DataFrame({"3 mois jusqu'à": map(month_name, months), unit: value.to_numpy()}),
        "nutrition-trend",
        {unit: "number"},
    )
    st.caption(
        f"En {unit}, sur trois mois glissants. Pointillés : le repère, {bound} "
        f"{number(target['target'])}."
    )


def sources() -> None:
    st.subheader("Repères et sources")
    targets = mart("dim_nutrition_targets")
    bound = targets["direction"].map({"min": "au moins ", "max": "au plus "})
    remark = targets["note_fr"].fillna("")
    remark = remark.where(targets["is_measurable"], "Non mesurable ici. " + remark)
    st.dataframe(
        pd.DataFrame(
            {
                "Méthode": targets["system"].map(SYSTEMS),
                "Repère": targets["label_fr"],
                "Cible": bound
                + targets["target"].map(number)
                + " "
                + targets["unit_fr"]
                + " "
                + targets["period"].map(_per),
                "Une portion": targets["serving_fr"].fillna(""),
                "Remarque": remark,
                "Source": targets["source_url"],
                "En savoir plus": targets["topic_url"],
            }
        ),
        width="stretch",
        hide_index=True,
        column_config={
            "Source": st.column_config.LinkColumn(display_text="Ouvrir"),
            "En savoir plus": st.column_config.LinkColumn(display_text="NutritionFacts.org"),
        },
    )
    st.caption(
        "Composition des aliments : Anses, table Ciqual 2025 (Licence Ouverte), une valeur "
        "moyenne par type d'aliment, pas celle de chaque marque. Méthode et conventions : "
        "`docs/nutrition.md`."
    )


chosen_scope = scope()
bought = chosen_scope.rows("mart_nutrition")
counted_servings = chosen_scope.rows("mart_food_servings")
st.title("Nutrition")
st.caption(chosen_scope.label.capitalize())
st.info(
    "Ce sont les **achats** du foyer chez Carrefour, pas ce que chacun a mangé : ni les autres "
    "magasins, ni les restaurants, ni la cantine, ni les restes jetés. Ces repères visent un "
    "adulte en bonne santé et ne remplacent pas un avis médical.",
    icon=":material/info:",
)
if bought["energy_kcal"].sum() <= 0:
    st.warning("Aucun aliment dont le poids soit connu sur cette période.")
else:
    covered_days = int(counted_servings.groupby("year_month")["days"].first().sum())
    key_figures(bought, covered_days)
    basis = st.radio(
        "Rapporter les achats à",
        [PER_ENERGY, PER_PERSON],
        captions=[
            "Une journée d'adulte : compare la composition du panier, quel que soit le foyer.",
            f"`HOUSEHOLD_SIZE` dans `.env` : {number(_household())}.",
        ],
        horizontal=True,
        key="basis",
    )
    is_per_person = basis == PER_PERSON
    kcal = bought["energy_kcal"].sum()
    adult_days_bought = covered_days * _household() if is_per_person else kcal / ADULT_KCAL
    kcal_each = kcal / covered_days / _household()
    if is_per_person and not 0.6 <= kcal_each / ADULT_KCAL <= 1.4:
        st.warning(
            f"Avec `HOUSEHOLD_SIZE={_household():g}`, les achats font {number(kcal_each)} kcal par "
            "personne et par jour : "
            + (
                "plus de monde partage sans doute ces courses. "
                if kcal_each > ADULT_KCAL
                else "une bonne part des repas vient sans doute d'ailleurs. "
            )
            + "Changer ce réglage dans `.env` puis lancer `make dbt`, ou rester sur "
            f"« {PER_ENERGY.lower()} »."
        )
    benchmarks = rates(counted_servings, adult_days_bought)
    daily_dozen(benchmarks)
    french_guidelines(benchmarks)
    if benchmarks["text"].str.startswith("≥").any():
        st.caption(
            "≥ : une partie de ces achats n'a pas de poids connu, le vrai total est plus haut."
        )
    trend(chosen_scope, is_per_person)
    composition(bought)
    left, right = st.columns(2, gap="large")
    with left:
        contributors(bought)
    with right:
        serving_costs(benchmarks, bought)
sources()
