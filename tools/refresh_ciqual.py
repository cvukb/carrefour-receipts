"""Refresh ``seed_ciqual_2025.csv``: the rows of Anses's food composition table we use.

    make refresh-ciqual

Reads the codes listed in ``seed_foods.csv``, downloads the official workbook and keeps
their energy and nutrients. The request carries nothing about you.

Source: Anses. 2025. Table de composition nutritionnelle des aliments Ciqual,
https://doi.org/10.57745/RDMHWY (Licence Ouverte), from
https://ciqual.anses.fr/#/cms/telechargement/node/20.
"""

import argparse
import csv
import io
import re
import urllib.request
from pathlib import Path

from openpyxl import load_workbook

URL = (
    "https://ciqual.anses.fr/assets/cms-files/aa2f9d380409ae5a/Table_Ciqual_2025_FR_2025_11_03.xlsx"
)
SEEDS = Path(__file__).resolve().parents[1] / "transform" / "seeds"
# Start of each column's header, once its line breaks are read as spaces.
COLUMNS = {
    "energy_kcal": "Energie, N x facteur Jones, avec fibres (kcal",
    "protein": "Protéines, N x 6.25",
    "fibre": "Fibres alimentaires",
    "sugars": "Sucres",
    "saturated_fat": "AG saturés",
    "salt": "Sel chlorure de sodium",
    "alcohol": "Alcool (éthanol)",
}


def number(text: object) -> float | None:
    """Read a cell: "1,5" is 1.5, "traces" and "< 0,5" count as 0, "-" is unknown."""
    value = str(text).replace(",", ".").strip()
    if value == "traces" or value.startswith("<"):
        return 0.0
    return None if value in ("-", "", "None") else float(value)


def main() -> None:
    """Extract the rows, refusing any code that is missing or has an unknown nutrient."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--file", type=Path, help="a workbook already downloaded")
    local = parser.parse_args().file
    if local:
        content = local.read_bytes()
    else:
        with urllib.request.urlopen(URL, timeout=60) as response:
            content = response.read()
    sheet = load_workbook(io.BytesIO(content), read_only=True)["composition nutritionnelle"]
    header, *rows = sheet.iter_rows(values_only=True)
    names = [re.sub(r"\s+", " ", str(name or "")) for name in header]
    index = {
        key: next(i for i, name in enumerate(names) if name.startswith(start))
        for key, start in {"code": "alim_code", "name": "alim_nom_fr", **COLUMNS}.items()
    }
    table = {str(row[index["code"]]): row for row in rows}

    with (SEEDS / "seed_foods.csv").open(encoding="utf-8", newline="") as foods:
        codes = sorted({row["ciqual_code"] for row in csv.DictReader(foods)} - {""}, key=int)
    if missing := [code for code in codes if code not in table]:
        raise SystemExit(f"Codes absents de la table Ciqual : {missing}")
    kept = [
        [code, re.sub(r"\s+", " ", str(table[code][index["name"]]))]
        + [number(table[code][index[key]]) for key in COLUMNS]
        for code in codes
    ]
    if unknown := [row[:2] for row in kept if None in row]:
        raise SystemExit(f"Valeur inconnue, choisir un autre code : {unknown}")
    with (SEEDS / "seed_ciqual_2025.csv").open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(["ciqual_code", "ciqual_name", *COLUMNS])
        writer.writerows(kept)
    print(f"{len(kept)} aliments : {SEEDS / 'seed_ciqual_2025.csv'}")


if __name__ == "__main__":
    main()
