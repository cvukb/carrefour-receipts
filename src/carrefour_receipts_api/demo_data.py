"""Deterministic fictional dataset, in the exact JSON shapes the Carrefour API returns.

Two uses: a demo without any personal data (``make demo``), and tests with a *known
answer* - the generator injects the price inflation, the loyalty gap and the cancelled
order that the marts are then expected to recover.

What it reproduces on purpose:

- several years of receipts but only the last ``loyalty_months`` of loyalty history,
  one of which is loaded yet empty (covered, no operation: not the same as unknown);
- terse uppercase receipt labels, with traps for naive keyword matching (GATEAU
  contains "eau", VINAIGRE contains "vin");
- Drive orders with a partially delivered line and one cancelled order.
"""

from __future__ import annotations

import argparse
import json
import random
from calendar import monthrange
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

FOOD_VAT, OTHER_VAT = "5.5", "20.0"


@dataclass(frozen=True)
class Product:
    """One fictional article. ``by_weight`` articles are priced per kilogram."""

    label: str
    price: float
    frequency: float  # probability of being in a given basket
    food: bool = True
    by_weight: bool = False


PRODUCTS: tuple[Product, ...] = (
    Product("BANANES BIO", 1.99, 0.55, by_weight=True),
    Product("POMMES GALA", 2.79, 0.40, by_weight=True),
    Product("MYRTILLES 125G", 2.99, 0.20),
    Product("CAROTTES", 1.49, 0.40, by_weight=True),
    Product("TOMATES GRAPPE", 2.99, 0.35, by_weight=True),
    Product("BROCOLI", 2.49, 0.25, by_weight=True),
    Product("EPINARDS FRAIS 250G", 2.29, 0.18),
    Product("OIGNONS JAUNES 1KG", 1.89, 0.20),
    Product("LENTILLES VERTES 500G", 1.95, 0.18),
    Product("POIS CHICHES BTE 400G", 1.05, 0.22),
    Product("HOUMOUS 175G", 2.15, 0.15),
    Product("NOIX CERNEAUX 125G", 3.45, 0.12),
    Product("GRAINES DE LIN 250G", 2.35, 0.05),
    Product("CURCUMA MOULU 38G", 2.25, 0.04),
    Product("FLOCONS AVOINE 500G", 1.55, 0.18),
    Product("PAIN COMPLET 500G", 1.99, 0.30),
    Product("BAGUETTE TRADITION", 1.10, 0.45),
    Product("RIZ BASMATI 1KG", 2.95, 0.12),
    Product("SPAGHETTI 500G", 1.15, 0.22),
    Product("LAIT DEMI ECREME 1L", 1.12, 0.50),
    Product("YAOURT NATURE X8", 1.75, 0.35),
    Product("COMTE AOP 200G", 4.25, 0.25),
    Product("BEURRE DOUX 250G", 2.55, 0.22),
    Product("OEUFS PLEIN AIR X12", 3.35, 0.28),
    Product("STEAK HACHE 5% 2X125G", 4.65, 0.22),
    Product("FILET DE POULET 300G", 5.45, 0.28),
    Product("JAMBON BLANC X4", 2.95, 0.30),
    Product("SAUMON FUME 120G", 5.95, 0.08),
    Product("THON ENTIER 140G", 2.35, 0.14),
    Product("PIZZA REINE 400G", 3.65, 0.15),
    Product("GATEAU MARBRE 300G", 2.45, 0.10),
    Product("CHOCOLAT NOIR 100G", 1.85, 0.25),
    Product("COLA ZERO 1.5L", 1.75, 0.15),
    Product("EAU MINERALE 6X1.5L", 3.25, 0.22),
    Product("THE VERT X25", 2.15, 0.10),
    Product("CAFE MOULU 250G", 3.45, 0.18),
    Product("VINAIGRE BALSAMIQUE 50CL", 2.85, 0.04),
    Product("HUILE OLIVE 75CL", 7.45, 0.08),
    Product("LIQUIDE VAISSELLE 500ML", 2.45, 0.10, food=False),
    Product("LESSIVE LIQUIDE 2L", 8.95, 0.07, food=False),
    Product("PAPIER TOILETTE X12", 5.45, 0.09, food=False),
    Product("DENTIFRICE MENTHE 75ML", 2.35, 0.08, food=False),
    Product("GEL DOUCHE 250ML", 2.65, 0.08, food=False),
    Product("PILES LR6 X8", 6.95, 0.03, food=False),
)

STORES = ("CARREFOUR DEMO NORD", "CARREFOUR DEMO SUD")


def _months(start: date, count: int) -> list[date]:
    first = start.year * 12 + start.month - 1
    return [date(m // 12, m % 12 + 1, 1) for m in range(first, first + count)]


def _price(product: Product, month_index: int, annual_inflation: float) -> float:
    return round(product.price * (1 + annual_inflation) ** (month_index / 12), 2)


def _receipt(
    rng: random.Random, day: date, month_index: int, seq: int, inflation: float, cagnotte: float
) -> dict[str, Any]:
    lines: list[dict[str, Any]] = []
    vat_totals = {FOOD_VAT: 0.0, OTHER_VAT: 0.0}
    immediate = deferred = 0.0
    for product in PRODUCTS:
        if rng.random() > product.frequency:
            continue
        unit = _price(product, month_index, inflation)
        weight = round(rng.uniform(0.3, 1.6), 3) if product.by_weight else None
        quantity = 1 if product.by_weight else rng.choice((1, 1, 1, 2))
        total = round(unit * (weight if weight is not None else quantity), 2)
        reduction = round(-0.2 * total, 2) if rng.random() < 0.08 else 0.0
        if rng.random() < 0.06:
            deferred += round(0.1 * total, 2)
        vat = FOOD_VAT if product.food else OTHER_VAT
        vat_totals[vat] += total + reduction
        immediate += reduction
        lines.append(
            {
                "vatPercentage": vat,
                "label": product.label,
                "quantity": quantity,
                "weight": weight,
                "unitTypeCode": "KG" if product.by_weight else "U",
                "unitPrice": unit,
                "totalPrice": total,
                "immediateDiscount": reduction,
            }
        )
    paid = round(sum(vat_totals.values()), 2)
    burned = round(min(cagnotte, paid), 2)
    payments = [{"amount": round(paid - burned, 2), "choice": "Carte bancaire", "type": "04"}]
    if burned:
        payments.append({"amount": burned, "choice": "Cagnotte fidelite", "type": "20"})
    store = rng.randrange(len(STORES))
    number = f"1-1-{seq:04d}"
    key = day.strftime("%Y%m%d")
    return {
        "type": "receiptDetails",
        "id": f"{store}000000000000_{key}_{number}",
        "attributes": {
            "dateKey": key,
            "gln": f"{store}000000000000",
            "retalixCode": f"{store:04d}",
            "receiptLabel": f"{day:%d.%m.%y} 09:00 {number}",
            "receiptNumber": number,
            "barcode": None,
            "storeName": STORES[store],
            "transactionDate": f"{day.isoformat()}T09:00:00",
            "totalPaidAmount": paid,
            "totalAmountBeforeDiscount": round(paid - immediate, 2),
            "totalAmountImmediateDiscount": round(immediate, 2),
            "totalAmountDeferredDiscount": round(-deferred, 2),
            "totalAmountVats": round(
                sum(v - v / (1 + float(rate) / 100) for rate, v in vat_totals.items()), 2
            ),
            "loyaltyCardNumber": "0000000000000000000",
            "paymentInfo": payments,
            "products": {"product": lines, "coupon": []},
            "vats": [],
        },
    }


def _order(
    rng: random.Random, day: date, month_index: int, number: int, inflation: float, cancelled: bool
) -> dict[str, Any]:
    products, total = [], 0.0
    picks = [p for p in PRODUCTS if not p.by_weight and rng.random() < p.frequency]
    for index, product in enumerate(picks):
        unit = _price(product, month_index, inflation)
        requested = rng.choice((1, 1, 2, 3))
        # First line of every fourth order is short-delivered.
        delivered = requested - 1 if index == 0 and number % 4 == 0 else requested
        ean = f"300000{PRODUCTS.index(product):07d}"
        total += unit * delivered
        products.append(
            {
                "type": "product",
                "id": str(index),
                "attributes": {
                    "ean": ean,
                    "title": product.label,
                    "brand": "DEMO",
                    "category": "ALIMENTAIRE" if product.food else "HYGIENE",
                    "orderLineIndex": index,
                    "quantity": {
                        "requested": requested,
                        "delivered": delivered,
                        "refunded": 0,
                    },
                    "offers": {
                        ean: {
                            "offer-1": {
                                "type": "offer",
                                "attributes": {
                                    "price": {
                                        "price": unit,
                                        "totalPrice": {
                                            "requested": round(unit * requested, 2),
                                            "immediateDiscount": 0.0,
                                        },
                                    }
                                },
                            }
                        }
                    },
                },
            }
        )
    total = round(total, 2)
    return {
        "attributes": {
            "orderNumber": str(number),
            "date": f"{day.isoformat()} 10:15:00",
            "serviceType": "PICKING_DRIVE",
            "deliveryChannel": "DRIVE",
            "orderStatus": "ANNULEE" if cancelled else "RECEPTIONNEE",
            "totalAmount": total,
            "immediateDiscountAmount": 0.0,
            "vatAt20": 0,
            "vatAt5": 0,
            "slot": {
                "dateBegin": f"{day.isoformat()} 16:30:00",
                "dateEnd": f"{day.isoformat()} 17:00:00",
            },
            "paymentInfos": [{"amount": total, "date": f"{day.isoformat()}T10:15", "choice": "CB"}],
            "productList": {"categories": [{"name": "TOUS", "products": products}]},
        }
    }


def generate(
    out: Path,
    *,
    start: date = date(2023, 1, 1),
    months: int = 36,
    loyalty_months: int = 12,
    annual_inflation: float = 0.04,
    seed: int = 7,
) -> dict[str, int]:
    """Write receipts, orders and loyalty JSON under ``out``; return document counts."""
    rng = random.Random(seed)
    counts = {"receipts": 0, "orders": 0, "loyalty": 0}

    def write(kind: str, name: str, doc: dict[str, Any]) -> None:
        path = out / kind / f"{name}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
        counts[kind] += 1

    cagnotte, order_number = 0.0, 200_000_000
    calendar = _months(start, months)
    for index, month in enumerate(calendar):
        last_day = monthrange(month.year, month.month)[1]
        # The second covered month has receipts but no loyalty operation at all.
        silent = index == months - loyalty_months + 1
        operations: list[dict[str, Any]] = []
        for seq, day in enumerate(
            sorted(rng.sample(range(1, last_day + 1), rng.choice((4, 5, 6))))
        ):
            when = month.replace(day=day)
            spend_cagnotte = cagnotte if cagnotte >= 5 and not silent else 0.0
            doc = _receipt(rng, when, index, seq + 1, annual_inflation, spend_cagnotte)
            attributes = doc["attributes"]
            if silent:
                attributes["totalAmountDeferredDiscount"] = 0
            earned = round(-attributes["totalAmountDeferredDiscount"], 2)
            burned = sum(p["amount"] for p in attributes["paymentInfo"] if p["type"] == "20")
            cagnotte = round(cagnotte + earned - burned, 2)
            write("receipts", f"receipt_{when:%Y%m%d}_{seq + 1}", doc)
            if earned or burned:
                operations.append(
                    {
                        "operationId": f"{when:%Y%m%d}{seq + 1:03d}",
                        "date": when.isoformat(),
                        "store": attributes["storeName"],
                        "earned": earned,
                        "burned": burned,
                        "canceled": False,
                    }
                )
        for _ in range(rng.choice((0, 1, 1, 2))):
            order_number += 1
            when = month.replace(day=rng.randint(1, last_day))
            cancelled = order_number == 200_000_005
            write(
                "orders",
                f"order_{order_number}",
                _order(rng, when, index, order_number, annual_inflation, cancelled),
            )
        if index >= months - loyalty_months:
            write(
                "loyalty",
                f"loyalty_{month:%Y%m}",
                {"_id": f"{month:%Y%m}", "history": operations},
            )
    return counts


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate a fictional Carrefour dataset.")
    parser.add_argument("--out", type=Path, default=Path("data/demo"))
    args = parser.parse_args()
    print(generate(args.out))
