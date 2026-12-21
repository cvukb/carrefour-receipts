"""Refresh ``seed_food_cpi.csv``: INSEE's monthly consumer price index for food.

    make refresh-cpi

Series 011813717, "Indice des prix à la consommation - Base 2025 - Ensemble des ménages -
France - Alimentation" (https://www.insee.fr/fr/statistiques/serie/011813717). The request
carries nothing about you. Uses the standard library only.
"""

import csv
import re
import urllib.request
from pathlib import Path

SERIES = "011813717"
URL = f"https://bdm.insee.fr/series/sdmx/data/SERIES_BDM/{SERIES}?startPeriod=2019-01"
SEED = Path(__file__).resolve().parents[1] / "transform" / "seeds" / "seed_food_cpi.csv"


def main() -> None:
    """Download the series and rewrite the seed, oldest month first."""
    with urllib.request.urlopen(URL, timeout=30) as response:
        xml = response.read().decode("utf-8")
    values = re.findall(r'TIME_PERIOD="(\d{4}-\d{2})" OBS_VALUE="([\d.]+)"', xml)
    if len(values) < 12:
        raise SystemExit(f"Réponse inattendue de l'INSEE : {xml[:300]}")
    with SEED.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(["month", "index_value"])
        writer.writerows((f"{month}-01", value) for month, value in sorted(values))
    print(f"{len(values)} mois, jusqu'à {max(values)[0]} : {SEED}")


if __name__ == "__main__":
    main()
