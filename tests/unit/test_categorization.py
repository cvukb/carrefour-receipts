"""Unit tests for product classification and pack-size parsing.

They run against the committed seeds: what matters is how the vocabulary and the
matching rules behave together on terse, cut receipt labels.
"""

import csv
from pathlib import Path

import pytest

from carrefour_receipts_api.categorization import (
    Classifier,
    FoodFinder,
    PackSize,
    parse_pack_size,
    read_decisions,
    tokenize,
)

pytestmark = pytest.mark.fast

SEEDS = Path(__file__).resolve().parents[2] / "transform" / "seeds"


def _seed(name: str) -> list[dict[str, str]]:
    with (SEEDS / f"{name}.csv").open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


@pytest.fixture(scope="module")
def classifier() -> Classifier:
    return Classifier(_seed("seed_product_keywords"), _seed("seed_subcategories"))


@pytest.mark.parametrize(
    "label, vat, expected",
    [
        ("BANANES BIO", "5.5", "fruit"),
        ("ŒUFS PLEIN AIR X12", "5.5", "egg"),
        ("10 0EUFS FRAIS", "5.5", "egg"),  # tills type a zero
        ("POMMES DE TERRE 2KG", "5.5", "potato"),  # not an apple
        # Words hidden inside others: "eau" in gateau, "vin" in vinaigre, "the" in thon.
        ("GATEAU MARBRE 300G", "5.5", "pastry"),
        ("VINAIGRE BALSAMIQUE", "5.5", "sauce_condiment"),
        ("THON ENTIER 140G", "5.5", "fish"),
        # The noun comes first, the flavour second.
        ("YAOURT FRUITS ROUGES", "5.5", "yogurt"),
        ("CHOCOLAT AMANDES", "5.5", "sweets"),
        # Same first word, different product.
        ("TOMATES CERISE 250G", "5.5", "vegetable"),
        ("PAIN DE MIE COMPLET", "5.5", "bread_whole"),
        ("PAIN DE MIE NATURE", "5.5", "bread"),
        # The VAT rate settles it.
        ("LAIT DEMAQUILLANT 200ML", "20.0", "beauty"),
        ("LAIT DEMI ECREME 1L", "5.5", "milk"),
        ("MOULES 1KG", "5.5", "fish"),
        ("MOULES A MUFFINS", "20.0", "home_goods"),
        ("LIQUIDE VAISSELLE 500ML", "20.0", "dishwashing"),
        ("PLANTE VERTE", "10.0", "plants_garden"),
        ("ECTPX R12 5.5%", "5.5", "adjustment"),
        # Till abbreviations, including a unit glued to the next word.
        ("1L HLE OLIVE", "5.5", "oil_fat"),
        ("4TR BLC PLT", "5.5", "processed_meat"),
        ("420GPIZZA FROMAGE", "5.5", "prepared_meal"),
    ],
)
def test_classifies_receipt_labels(classifier, label, vat, expected):
    assert classifier.classify(label, vat) == expected


def test_unknown_label_is_not_guessed(classifier):
    assert classifier.classify("ZXQW 12", "20.0") is None


def test_impossible_vat_rate_discards_a_match(classifier):
    assert classifier.classify("BANANE", "5.5") == "fruit"
    assert classifier.classify("BANANE", "20.0") is None


def test_last_word_may_be_cut_only_on_a_full_length_label(classifier):
    assert classifier.classify("FILET 12 CLEMENTIN", "5.5") == "fruit"  # 18 characters: cut
    assert classifier.classify("CLEMENTIN", "5.5") is None


def test_missing_vat_rate_is_accepted(classifier):
    assert classifier.classify("Yaourt nature", None) == "yogurt"
    assert classifier.classify("Yaourt nature", float("nan")) == "yogurt"


def test_tokenize_normalizes_words():
    assert tokenize("Crèmes FRAÎCHES de l'Isère 6X20CL") == [
        "creme",
        "fraiche",
        "isere",
        "6",
        "x",
        "20",
        "cl",
    ]


@pytest.mark.parametrize(
    "text, expected",
    [
        ("6X1.5L EAU", PackSize(milliliters=9000, pieces=6)),
        ("125GX16 YAOURT", PackSize(grams=2000, pieces=16)),
        ("16X125 YAOURT NAT", PackSize(grams=2000, pieces=16)),
        ("BTE 6X33CL COLA", PackSize(milliliters=1980, pieces=6)),
        ("PATES 500GR", PackSize(grams=500)),
        ("CAROTTES 1.5KG", PackSize(grams=1500)),
        ("KG TOMATE", PackSize(grams=1000)),
        ("10 OEUFS FRAIS", PackSize(pieces=10)),
        ("OEUFS X12", PackSize(pieces=12)),
        ("la bouteille d'1,5L", PackSize(milliliters=1500)),
        ("les 8 pots de 125g", PackSize(grams=1000, pieces=8)),
        ("CHOCOLAT 70% NOIR", PackSize()),
        ("CHEWING GUM 5X10", PackSize()),  # pieces, not grams
        ("BANANES", PackSize()),
        ("ENDIVES SCH.500G", PackSize(grams=500)),
        ("1.5K POMMES", PackSize(grams=1500)),
        ("420GPIZZA", PackSize(grams=420)),
        ("12 0EUFS", PackSize(pieces=12)),  # a zero typed for an O
        ("150+50G CHIPS", PackSize(grams=200)),
        ("600G X100 BISCOTTES", PackSize(grams=600, pieces=100)),  # the pack, not each
    ],
)
def test_parses_pack_sizes(text, expected):
    assert parse_pack_size(text) == expected


@pytest.fixture(scope="module")
def foods():
    return FoodFinder(_seed("seed_foods"))


@pytest.mark.parametrize(
    "label, subcategory, expected",
    [
        ("LENTILLES VERTES 500G", "legume", "dry_lentil"),
        ("POIS CHICHES", "legume", "legume"),  # default of its subcategory
        ("CREME UHT 30%", "butter_cream", "cream"),
        ("LAIT UHT ECREME 1L", "milk", "skimmed_milk"),
        ("LAIT DEMI ECREME 1L", "milk", "semi_skimmed_milk"),
        ("LAIT 1,2% MG 6X1L", "milk", "semi_skimmed_milk"),
        ("LAIT ECREME EN POUDRE", "milk", "powdered_milk"),
        ("AROME MAGGI 250G", "sauce_condiment", "fish_sauce"),
        ("BEURRE GASTRONOMIQUE", "butter_cream", "butter"),
        ("NUGGETS DE POULET", "processed_meat", "nuggets"),
        ("BLANC DE POULET 4T", "processed_meat", "poultry_ham"),
        ("GRESSINS OLIVE", "savory_snack", "breadstick"),
        ("CITRONS VERTS DOUX", "fruit", "lime"),
        ("EAU 6X1.5L", "water", None),  # nothing to count
        ("LENTILLES", None, None),
    ],
)
def test_finds_the_nutrition_profile(foods, label, subcategory, expected):
    assert foods.find(label, subcategory) == expected


def test_foods_are_consistent():
    rows, targets = _seed("seed_foods"), _seed("seed_nutrition_targets")
    defaults = [row["subcategory"] for row in rows if not row["keywords"]]
    assert len(defaults) == len(set(defaults)), "one default per subcategory"
    assert {row["subcategory"] for row in rows} == set(defaults), "and none without"
    for system, column in (("daily_dozen", "dozen"), ("pnns", "pnns")):
        keys = {t["target_key"] for t in targets if t["system"] == system}
        for row in rows:
            group, grams = row[f"{column}_group"], row[f"{column}_grams"]
            assert bool(group) == bool(grams), row["food"]
            assert not group or group in keys, row["food"]


def test_local_decisions_are_read_by_label(tmp_path):
    path = tmp_path / "labels.csv"
    assert read_decisions(path) == {}
    path.write_text("product_label,subcategory,decided_by\nABC,fruit,hand\n", encoding="utf-8")
    assert read_decisions(path)["ABC"]["subcategory"] == "fruit"


def test_seeds_are_consistent():
    subcategories = {row["subcategory"] for row in _seed("seed_subcategories")}
    keywords = _seed("seed_product_keywords")
    assert {row["subcategory"] for row in keywords} <= subcategories
    pairs = [(row["keyword"], row["subcategory"]) for row in keywords]
    assert len(pairs) == len(set(pairs))
