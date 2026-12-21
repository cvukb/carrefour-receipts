"""Let the configured model classify product labels, into a file you can correct.

    make classify    # then review data/product_labels.csv, and `make dbt`

Generic keywords cannot guess every till abbreviation. The model reads the labels that
have no decision yet (label and VAT rate only: no price, date, store or card) and writes
one row per label. The next build uses the file, and later runs only ask about new
labels, so your corrections are never overwritten.
"""

from __future__ import annotations

import argparse
import csv
from collections.abc import Sequence
from pathlib import Path

from pydantic import BaseModel
from pydantic_ai import Agent, ModelRetry
from pydantic_ai.models import Model

from carrefour_receipts_api import config
from carrefour_receipts_api.assistant.agent import _run, explain_error
from carrefour_receipts_api.categorization import read_decisions
from carrefour_receipts_api.db import connect_read_only

BATCH_SIZE = 150
COLUMNS = ("product_label", "subcategory", "decided_by")

INSTRUCTIONS = """\
Tu classes des libellés de tickets de caisse Carrefour (France), très abrégés et coupés
à 18 caractères environ. Pour chaque numéro, donne la sous-catégorie du produit.
- Le nom principal compte, pas le parfum : un yaourt à la fraise est `yogurt`.
- La TVA aide : 5,5 % alimentation (et protections féminines, livres) ; 20 % hygiène,
  entretien, équipement, alcool, confiseries ; 10 % plantes et fleurs.
- Abréviations fréquentes : BLE ou BTE = bouteille ou boîte, FLT = filet, BQ = barquette,
  PLT = poulet ou plateau, PDT = pomme de terre, SF = saumon fumé, SH ou SHP = shampoing,
  DCH = douche, HLW = Hollywood, LT = lait ou lot, CRF = Carrefour, TR = tranche.
- Cas limites : volaille panée (nuggets, cordon bleu) et viande cuite en tranches =
  `processed_meat` ; barres de céréales = `pastry` ; purée ou beurre de cacahuète ou
  d'amande = `nuts_seeds` ; olives = `savory_snack` ; cornichons = `sauce_condiment` ;
  tomates pelées, pulpe et coulis = `vegetable` ; steak de soja et falafels = `legume` ;
  margarine (SH = St Hubert, oméga 3, TVA 20 %) = `oil_fat` ; brandade, acras et pâtes
  farcies = `prepared_meal` ; cubes de bouillon = `grocery_other` ; vaisselle jetable =
  `kitchen_supplies`.
- Réponds `unknown` si tu ne peux vraiment pas trancher, plutôt que d'inventer.

Sous-catégories :
"""


class Classified(BaseModel):
    """The model's answer for one label."""

    number: int
    subcategory: str


def classify_labels(
    labels: Sequence[tuple[str, str | None]],
    subcategories: dict[str, str],
    model: Model | str | None = None,
) -> dict[str, str]:
    """Return ``label -> subcategory`` (``""`` when the model cannot tell).

    ``labels`` are ``(label, vat_rate)`` pairs; ``subcategories`` maps keys to French names.
    """
    agent = Agent(
        model or config.ASSISTANT_MODEL,
        output_type=list[Classified],
        instructions=INSTRUCTIONS + "\n".join(f"- {k} : {v}" for k, v in subcategories.items()),
        retries=3,
    )

    @agent.output_validator
    def complete_and_known(answers: list[Classified]) -> list[Classified]:
        unknown = {a.subcategory for a in answers} - {*subcategories, "unknown"}
        missing = set(range(1, len(labels) + 1)) ^ {a.number for a in answers}
        if unknown or missing:
            raise ModelRetry(
                f"Sous-catégories inconnues : {sorted(unknown)}. "
                f"Numéros absents ou en trop : {sorted(missing)}. Renvoie la liste complète."
            )
        return answers

    prompt = "\n".join(
        f"{number}. {label}" + (f" (TVA {vat} %)" if vat else "")
        for number, (label, vat) in enumerate(labels, 1)
    )
    answers = _run(agent.run(prompt)).output
    return {
        labels[a.number - 1][0]: "" if a.subcategory == "unknown" else a.subcategory
        for a in answers
    }


def main() -> None:
    """Classify every label without a decision, saving after each batch."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--out", type=Path, default=config.PRODUCT_LABELS_FILE)
    parser.add_argument("--limit", type=int, default=None, help="Classify at most N labels.")
    args = parser.parse_args()
    if problem := config.assistant_problem():
        raise SystemExit(problem)

    with connect_read_only() as connection:
        labels = connection.execute(
            "select product_label, vat_percentage from dim_products order by product_label"
        ).fetchall()
        subcategories = dict(
            connection.execute("select subcategory, label_fr from dim_subcategories").fetchall()
        )
    decisions = read_decisions(args.out)
    todo = [row for row in labels if row[0] not in decisions][: args.limit]
    print(f"{len(labels)} libellés, {len(todo)} à classer avec {config.ASSISTANT_MODEL}")
    for start in range(0, len(todo), BATCH_SIZE):
        try:
            answers = classify_labels(todo[start : start + BATCH_SIZE], subcategories)
        except Exception as exc:
            raise SystemExit(f"{explain_error(exc)} Les lots terminés sont enregistrés.") from exc
        for label, subcategory in answers.items():
            decisions[label] = dict(zip(COLUMNS, (label, subcategory, "model"), strict=True))
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with args.out.open("w", encoding="utf-8", newline="") as file:
            writer = csv.DictWriter(file, COLUMNS, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(sorted(decisions.values(), key=lambda row: row["product_label"]))
        print(f"  {min(start + BATCH_SIZE, len(todo))}/{len(todo)}", flush=True)
    print(f"Décisions dans {args.out} : relisez-les, puis lancez `make dbt`.")


if __name__ == "__main__":
    main()
