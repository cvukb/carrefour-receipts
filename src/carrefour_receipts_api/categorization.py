"""Turn a terse product label into a subcategory and a pack size.

Receipt labels are uppercase, abbreviated, and cut at about 18 characters
("6X1L LT 1/2 ECR", "125GX4 YRT NAT"). Substring or fuzzy matching finds "eau" in
GATEAU and "vin" in VINAIGRE, so keywords are compared word by word here:

- accents, plurals and small words (de, la, au...) are ignored;
- the last word of a cut label may match the beginning of a keyword;
- the VAT rate rules out impossible answers (LAIT DEMAQUILLANT at 20% is not milk);
- when several keywords fit, the first in the label wins, then the longest (in French
  the noun comes first: YAOURT FRUITS ROUGES is a yogurt). A keyword's priority comes
  before that: 1 for unambiguous words, -1 for brands and flavours.

Deterministic and free of heavy dependencies: ``dim_products`` runs it in every build.
"""

from __future__ import annotations

import csv
import re
import unicodedata
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

STOPWORDS = frozenset(
    "a au aux avec d de des du en et l la le les ou par pour s sans sur un une".split()
)
# Receipts cut labels at 18 characters: from this length on, the last word may be partial.
CUT_LABEL_LENGTH = 17


def tokenize(text: str) -> list[str]:
    """Lowercase words without accents, plurals or stopwords; digits split from letters."""
    text = unicodedata.normalize("NFKD", text.lower().replace("œ", "oe"))
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = re.sub(r"\b0eufs?\b", "oeuf", text)  # tills type "0EUFS" with a zero
    text = re.sub(r"(?<=[a-z])x(?=\d)", " x", text)  # "RAISINSX1"
    text = re.sub(r"(?<=\d{3})(k?g|[cm]l)(?=[a-z]{4})", r"\1 ", text)  # "420GPIZZA"
    words = re.findall(r"[a-z]+|\d+", text)
    return [w[:-1] if len(w) > 3 and w[-1] in "sx" else w for w in words if w not in STOPWORDS]


@dataclass(frozen=True)
class Keyword:
    """A keyword entry: its words, target subcategory, and priority (-1, 0 or 1)."""

    words: tuple[str, ...]
    subcategory: str
    priority: int


class Classifier:
    """Keyword classifier built from the two dbt seeds."""

    def __init__(self, keywords: list[dict], subcategories: list[dict]) -> None:
        """Index ``keywords`` by first word; read each subcategory's possible VAT rates."""
        self._vat = {s["subcategory"]: _rates(s["vat_rates"]) for s in subcategories}
        self._index: dict[str, list[Keyword]] = defaultdict(list)
        for row in keywords:
            words = tuple(tokenize(str(row["keyword"])))
            if words:
                self._index[words[0]].append(
                    Keyword(words, row["subcategory"], int(row["priority"]))
                )
        self._first_words = sorted(self._index)

    def classify(self, label: str, vat_rate: str | float | None = None) -> str | None:
        """Best subcategory for ``label``, or ``None`` when no keyword fits."""
        words = tokenize(label)
        cut = len(label.strip()) >= CUT_LABEL_LENGTH
        rate = _rate(vat_rate)
        best: tuple[tuple[int, int, int, int], str] | None = None
        for position in range(len(words)):
            for keyword in self._candidates(words, position, cut):
                if rate is not None and rate not in self._vat[keyword.subcategory]:
                    continue
                rank = (
                    keyword.priority,
                    -position,
                    len(keyword.words),
                    sum(map(len, keyword.words)),
                )
                if best is None or rank > best[0]:
                    best = (rank, keyword.subcategory)
        return best[1] if best else None

    def _candidates(self, words: list[str], position: int, cut: bool) -> list[Keyword]:
        word = words[position]
        found = [k for k in self._index.get(word, ()) if _matches(k, words, position, cut)]
        if not found and cut and position == len(words) - 1 and len(word) >= 5:
            for first in self._first_words:
                if first.startswith(word):
                    found += [k for k in self._index[first] if len(k.words) == 1]
        return found


def _matches(keyword: Keyword, words: list[str], position: int, cut: bool) -> bool:
    for offset, expected in enumerate(keyword.words):
        index = position + offset
        if index >= len(words):
            return False
        if words[index] == expected:
            continue
        is_cut_word = cut and offset > 0 and index == len(words) - 1 and len(words[index]) >= 2
        if not (is_cut_word and expected.startswith(words[index])):
            return False
    return True


def _rate(value: str | float | None) -> float | None:
    try:
        rate = float(value) if value is not None else None
    except ValueError:
        return None
    return None if rate is None or rate != rate else rate  # NaN from pandas


def _rates(value: str | float) -> frozenset[float]:
    return frozenset(float(rate) for rate in str(value).split("|"))


# --- Local decisions ----------------------------------------------------------
def read_decisions(path: Path) -> dict[str, dict[str, str]]:
    """Rows of the local decisions file, by label (empty when there is no file)."""
    if not path.exists():
        return {}
    with path.open(encoding="utf-8", newline="") as file:
        return {row["product_label"]: row for row in csv.DictReader(file)}


# --- Pack size ---------------------------------------------------------------
_NUMBER = r"(\d+(?:[.,]\d+)?)"
_UNIT = r"(kg|gr|g|cl|ml|dl|l)(?![a-wyz])"  # "125GX16": an x may follow the unit
_FACTORS = {"kg": 1000, "gr": 1, "g": 1, "l": 1000, "dl": 100, "cl": 10, "ml": 1}
_MULTIPACK = re.compile(rf"(\d+)\s*x\s*{_NUMBER}\s*{_UNIT}")
_MULTIPACK_REVERSED = re.compile(rf"{_NUMBER}\s*{_UNIT}\s*x\s*(\d+)")
_MULTIPACK_WORDS = re.compile(rf"\b(\d+)\s+\D{{3,25}}?(?:d'|de\s+){_NUMBER}\s*{_UNIT}")
_MULTIPACK_NO_UNIT = re.compile(r"(?<![\d.,])(\d{1,2})\s*x\s*(\d{2,3})(?![\da-z.,])")
_SINGLE = re.compile(rf"(?<![\d.,]){_NUMBER}\s*{_UNIT}")
_PIECES = re.compile(r"(?:^|\s)x?(\d{1,3})(?:x)?(?=\s+[a-z])|(?<![\da-z])x\s?(\d{1,3})\b")


@dataclass(frozen=True)
class PackSize:
    """What one unit sold contains: ``grams`` or ``milliliters``, and ``pieces``."""

    grams: float | None = None
    milliliters: float | None = None
    pieces: int | None = None


def parse_pack_size(text: str) -> PackSize:
    """Read the net content out of a label: "6X1.5L EAU" is 9 L in 6 pieces."""
    text = unicodedata.normalize("NFKD", text.lower())
    amount: float | None = None
    unit = "g"
    pieces: int | None = None
    if match := _MULTIPACK.search(text):
        pieces, amount, unit = int(match[1]), int(match[1]) * _number(match[2]), match[3]
    elif match := _MULTIPACK_REVERSED.search(text):
        pieces, amount, unit = int(match[3]), int(match[3]) * _number(match[1]), match[2]
    elif match := _MULTIPACK_WORDS.search(text):
        pieces, amount, unit = int(match[1]), int(match[1]) * _number(match[2]), match[3]
    elif match := _SINGLE.search(text):
        amount, unit = _number(match[1]), match[2]
    elif (match := _MULTIPACK_NO_UNIT.search(text)) and int(match[2]) >= 50:
        pieces, amount = int(match[1]), float(int(match[1]) * int(match[2]))  # "16X125 YAOURT"
    elif re.match(r"kg\s", text):
        amount, unit = 1.0, "kg"
    if pieces is None and (match := _PIECES.search(text)):
        pieces = int(match[1] or match[2])
    if not amount:
        return PackSize(pieces=pieces)
    content = round(amount * _FACTORS[unit], 3)
    if unit in ("kg", "gr", "g"):
        return PackSize(grams=content, pieces=pieces)
    return PackSize(milliliters=content, pieces=pieces)


def _number(text: str) -> float:
    return float(text.replace(",", "."))
