"""Build the assistant's grounding context (the "schema card") from dbt + DuckDB.

The schema is small enough to fit whole in the agent's **system prompt**, so there is no
vector store. The card describes the queryable analytical layer (facts/dims/intermediate/
marts) — table grains + column types (live DuckDB introspection) + column descriptions
(dbt ``manifest.json``) — plus a handful of curated question→SQL examples that act as a
lightweight semantic layer for the most common financial questions.
"""

from __future__ import annotations

import json
from pathlib import Path

import duckdb

from carrefour_receipts_api.assistant.sql_guard import ALLOWED_TABLE_PREFIXES
from carrefour_receipts_api.db import connect_read_only

_MANIFEST_PATH = Path("transform/target/manifest.json")

# Curated question → SQL examples (few-shot). They double as a semantic layer for the
# common financial questions and show the model the marts (pre-aggregated) AND the facts
# (ad-hoc aggregation at line/receipt/day grain). Keep these aligned with the marts.
EXAMPLE_QUERIES: list[tuple[str, str]] = [
    (
        "Combien ai-je dépensé par catégorie cette année ?",
        "select category, round(sum(spend), 2) as spend\n"
        "from main.mart_category_insights\n"
        "where year_month >= strftime(date_trunc('year', current_date), '%Y-%m')\n"
        "group by 1 order by spend desc",
    ),
    (
        "Magasin vs Drive : combien sur chaque canal au total ?",
        "select channel, round(sum(total_paid), 2) as total_paid\n"
        "from main.mart_monthly_spend group by 1 order by total_paid desc",
    ),
    (
        "Combien la cagnotte fidélité m'a fait gagner cette année ?",
        "select round(sum(earned_amount), 2) as cagnotte_gagnee,\n"
        "  count(*) filter (coverage = 'unknown') as mois_inconnus\n"
        "from main.mart_loyalty_coverage\n"
        "where year_month >= strftime(date_trunc('year', current_date), '%Y-%m')",
    ),
    (
        "Quelle réduction immédiate ai-je eue mois par mois ?",
        "select year_month, round(sum(immediate_discount), 2) as reduction_immediate\n"
        "from main.mart_monthly_spend group by 1 order by year_month",
    ),
    (
        "Mes courses jour par jour ce mois-ci (ad-hoc sur les faits)",
        "select purchase_date, round(sum(total_paid), 2) as paid\n"
        "from main.int_purchases\n"
        "where strftime(purchase_date, '%Y-%m') = strftime(current_date, '%Y-%m')\n"
        "group by 1 order by purchase_date",
    ),
    (
        "Top 10 des produits les plus achetés (quantité)",
        "select product_label, round(sum(quantity), 2) as quantity\n"
        "from main.int_purchase_lines\n"
        "group by 1 order by quantity desc limit 10",
    ),
    (
        "Évolution du prix moyen du lait",
        "select year_month, channel, round(avg_unit_price, 2) as avg_unit_price\n"
        "from main.mart_product_prices\n"
        "where product_label ilike '%lait%' order by year_month",
    ),
    (
        "Pourquoi mes dépenses ont-elles changé sur un an ?",
        "select effect, round(sum(amount), 2) as effet\n"
        "from main.mart_spend_change\n"
        "where window_month = (select max(window_month) from main.mart_spend_change)\n"
        "group by 1 order by abs(effet) desc",
    ),
    (
        "Combien ai-je vraiment économisé par an, tout compris ?",
        "select left(year_month, 4) as annee,\n"
        "  round(sum(immediate_discount + loyalty_burned + voucher_saving), 2) as economies,\n"
        "  sum(immediate_discount + loyalty_burned + voucher_saving) / sum(shelf_spend) as taux\n"
        "from main.mart_monthly_overview group by 1 order by 1",
    ),
    (
        "Mes courses respectent-elles les repères nutritionnels en 2025 ?",
        "with energie as (\n"
        "  select sum(energy_kcal) / 2000 as journees\n"
        "  from main.mart_nutrition where year_month like '2025-%'\n"
        ")\n"
        "select t.label_fr, round(sum(s.amount) / any_value(e.journees), 2) as par_jour,\n"
        "  t.direction, t.target_per_day, sum(s.unweighed_spend) > 0 as est_un_minimum\n"
        "from main.mart_food_servings s cross join energie e\n"
        "join main.dim_nutrition_targets t using (system, target_key)\n"
        "where s.year_month like '2025-%' and t.system <> 'daily_dozen'\n"
        "group by all order by any_value(t.position)",
    ),
]


def _load_manifest_descriptions(manifest_path: Path) -> dict[str, dict[str, object]]:
    """Return ``{table_name: {"description": str, "columns": {col: desc}}}`` from dbt."""
    if not manifest_path.exists():
        return {}
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    out: dict[str, dict[str, object]] = {}
    for node in manifest.get("nodes", {}).values():
        if node.get("resource_type") != "model" or node.get("schema") != "main":
            continue
        cols = {c: (v.get("description") or "") for c, v in (node.get("columns") or {}).items()}
        out[node["name"]] = {"description": node.get("description") or "", "columns": cols}
    return out


def _allowed_tables(con: duckdb.DuckDBPyConnection) -> list[str]:
    """Names of ``main`` tables/views in the analytical-layer allowlist, sorted."""
    rows = con.execute(
        "select table_name from information_schema.tables where table_schema = 'main' "
        "order by table_name"
    ).fetchall()
    return [r[0] for r in rows if r[0].startswith(ALLOWED_TABLE_PREFIXES)]


def _history(con: duckdb.DuckDBPyConnection) -> list[str]:
    """What the data covers: the model would otherwise count back from today."""
    row = con.execute(
        "select min(purchase_date)::date, max(purchase_date)::date from main.int_purchases"
    ).fetchone()
    if not row or row[0] is None:
        return ["Aucun achat n'est chargé."]
    return [
        f"PÉRIODE — achats du {row[0]:%Y-%m-%d} au {row[1]:%Y-%m-%d}. « Récemment », « les 12 "
        "derniers mois », « le mois prochain » se comptent à partir du dernier achat, pas "
        "d'aujourd'hui.",
    ]


_DIALECT = [
    "Dialecte SQL : DuckDB. Tables interrogeables (schéma `main`). N'utilise QUE "
    "celles-ci ; ne requête jamais les tables raw.* ou stg_*. Les marts sont "
    "pré-agrégées (rapides) ; les faits fct_*/int_* permettent une agrégation ad-hoc au "
    "grain ligne/ticket/jour. `channel` vaut 'store' (magasin) ou 'drive'.",
]

_METHOD = [
    "MÉTHODE — pour chaque question :",
    "1. Appelle `run_sql` avec une requête SELECT. N'affirme jamais un chiffre qui ne "
    "vient pas d'un résultat ; si les données ne permettent pas de répondre, dis-le.",
    "2. Pour une évolution dans le temps ou une comparaison, enchaîne avec `make_chart` "
    "sur le numéro du résultat. Pour un chiffre isolé, pas de graphique.",
    "3. Termine par une synthèse d'une à trois phrases qui répond à la question. Le "
    "tableau et le graphique sont déjà affichés à l'utilisateur : ne les recopie pas.",
]

_DEFINITIONS = [
    "DÉFINITIONS — à respecter sauf demande contraire :",
    "- « Dépensé », « payé », « budget » : `total_paid` (mart_monthly_spend, "
    "int_purchases), les deux canaux réunis.",
    "- Dépense d'un produit ou d'une catégorie : `total_after_discount` des lignes "
    "(int_purchase_lines) ou `spend` (mart_category_insights).",
    "- « Panier moyen » : total payé divisé par le nombre d'achats, remboursements exclus "
    "(int_purchases, `not is_return`).",
    "- Prix moyen d'un produit : `sum(total_price) / sum(priced_quantity)` (au kilo si "
    "`is_sold_by_weight`, à l'article sinon), pas la moyenne des moyennes mensuelles.",
    "- Types de produits : colonne `subcategory`, noms français dans dim_subcategories. "
    "Préfère-la à un filtre sur le libellé, très abrégé sur les tickets.",
    "- Cagnotte gagnée : mart_loyalty_coverage. `earned_amount` est NULL les mois où "
    "`coverage = 'unknown'` : dis alors que le total est partiel, ne parle jamais de 0 €.",
    "- « Remises », « remises immédiates » : `immediate_discount` seul. « Économies » ou "
    "« taux de remise réel » : `immediate_discount + loyalty_burned + voucher_saving` "
    "(bons d'achat achetés sous leur valeur), rapporté à `shelf_spend` "
    "(mart_monthly_overview).",
    "- Inflation personnelle : dernière ligne de mart_inflation (12 derniers mois complets "
    "contre les 12 d'avant), avec son intervalle, à côté de `insee_inflation`. Les taux "
    "sont des fractions : 0.04 = 4 %.",
    "- Variation de la dépense : mart_spend_change, dont les effets s'additionnent ; une "
    "fenêtre de 12 mois par `window_month`, prends la dernière. "
    "Prévision : mart_spend_forecast, à donner avec `low` et `high` ; ne prévois rien "
    "toi-même.",
    "- Nutrition (mart_nutrition, mart_food_servings) : ce sont des ACHATS du foyer, "
    "jamais ce qui a été mangé ; dis-le à chaque réponse. Rapporte les quantités à "
    "2 000 kcal achetées (`2000 * sum(x) / sum(energy_kcal)`), sauf si une quantité totale "
    "est demandée. Une ligne `is_nutritive` sans poids connu (`weight_source = 'unknown'`, "
    "`unweighed_spend` > 0) fait du total un minimum. Pas de conseil médical.",
]


def schema_card(db_path: str | None = None, manifest_path: Path | None = None) -> str:
    """The dashboard assistant's system prompt: its role and method, then the data."""
    role = [
        "Tu es un analyste financier rigoureux qui aide un foyer à comprendre ses dépenses "
        "de courses Carrefour (tickets en magasin + commandes Drive en ligne + fidélité/"
        "cagnotte).",
        "",
        "RÉPONDS TOUJOURS EN FRANÇAIS. Montants en euros (€), dates au format français. Sois "
        "concis : une réponse chiffrée et claire, sans recopier le SQL ni les lignes brutes.",
        "",
    ]
    return "\n".join([*role, *_DIALECT, "", *_METHOD, "", _reference(db_path, manifest_path)])


def data_card(db_path: str | None = None, manifest_path: Path | None = None) -> str:
    """The data alone, for a client that brings its own model and manners (MCP server)."""
    return "\n".join([*_DIALECT, "", _reference(db_path, manifest_path)])


def _reference(db_path: str | None, manifest_path: Path | None) -> str:
    """Metric definitions, period covered, tables with their columns, example queries."""
    descriptions = _load_manifest_descriptions(manifest_path or _MANIFEST_PATH)
    lines: list[str] = [*_DEFINITIONS, ""]

    con = connect_read_only(db_path)
    try:
        lines += [*_history(con), ""]
        for table in _allowed_tables(con):
            meta = descriptions.get(table, {})
            desc = str(meta.get("description") or "").strip()
            col_desc_raw = meta.get("columns") or {}
            col_desc: dict[str, object] = col_desc_raw if isinstance(col_desc_raw, dict) else {}
            lines.append(f"### main.{table}" + (f" — {desc}" if desc else ""))
            cols = con.execute(
                "select column_name, data_type from information_schema.columns "
                "where table_schema = 'main' and table_name = ? order by ordinal_position",
                [table],
            ).fetchall()
            for col_name, col_type in cols:
                cd = str(col_desc.get(col_name, "")).strip()
                lines.append(f"- {col_name} ({col_type})" + (f": {cd}" if cd else ""))
            lines.append("")
    finally:
        con.close()

    lines.append("Exemples de questions et le SQL qui y répond :")
    for question, sql in EXAMPLE_QUERIES:
        lines.append(f"\nQ: {question}\nSQL:\n{sql}")
    return "\n".join(lines)
