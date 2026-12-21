"""Deterministic fictional dataset, in the exact JSON shapes the Carrefour API returns.

Two uses: a demo without any personal data (``make demo``), and tests with a *known
answer* - the generator injects the price inflation, the loyalty gaps and the cancelled
order that the marts are then expected to recover.

What it reproduces on purpose, because real extracts do it:

- whole amounts written as integers (0, 5) next to decimals (-1.1);
- several years of receipts but only ``loyalty_months`` of loyalty history, one of which
  is loaded yet empty (covered, no operation: not the same as unknown), and never the
  current month;
- ``GAP_MONTHS`` where the receipts themselves stop reporting the cagnotte earned;
- a loyalty bonus without any receipt, checkout coupons, refund slips, several payment
  methods, the cagnotte per programme on recent receipts;
- terse uppercase labels, with traps for naive keyword matching (GATEAU contains "eau",
  VINAIGRE contains "vin");
- Drive orders with a short-delivered line, a multi-buy whose units sit outside the
  product list, a refundable bag deposit, and one cancelled order.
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

BAG = Product("SACS REUTILISABLES CONSIGNES", 0.35, 0.0, food=False)

# Month positions where the receipts report no cagnotte earned, although it is being spent.
GAP_MONTHS = frozenset({14, 15, 16})

STORES = ("CARREFOUR DEMO NORD", "CARREFOUR DEMO SUD")


def _months(start: date, count: int) -> list[date]:
    first = start.year * 12 + start.month - 1
    return [date(m // 12, m % 12 + 1, 1) for m in range(first, first + count)]


def _price(product: Product, month_index: int, annual_inflation: float) -> float:
    return round(product.price * (1 + annual_inflation) ** (month_index / 12), 2)


def _amount(value: float) -> float | int:
    """Round to cents, as an integer when whole: that is how the API writes amounts."""
    value = round(value, 2)
    return int(value) if value == int(value) else value


def _receipt(
    rng: random.Random, day: date, month_index: int, seq: int, inflation: float, cagnotte: float
) -> dict[str, Any]:
    lines: list[dict[str, Any]] = []
    vat_totals = {FOOD_VAT: 0.0, OTHER_VAT: 0.0}
    rewards: dict[str, float] = {}
    for product in PRODUCTS:
        if rng.random() > product.frequency:
            continue
        unit = _price(product, month_index, inflation)
        weight = round(rng.uniform(0.3, 1.6), 3) if product.by_weight else None
        quantity = 1 if product.by_weight else rng.choice((1, 1, 1, 2))
        total = round(unit * (weight if weight is not None else quantity), 2)
        reduction = round(-0.2 * total, 2) if rng.random() < 0.08 else 0.0
        if rng.random() < 0.12:
            programme = "AVANTAGES -10% CLUB" if product.food else "PROMOTIONS"
            rewards[programme] = rewards.get(programme, 0.0) + round(0.1 * total, 2)
        vat = FOOD_VAT if product.food else OTHER_VAT
        vat_totals[vat] += total + reduction
        lines.append(
            {
                "vatPercentage": vat,
                "label": product.label,
                "quantity": quantity,
                "weight": weight,
                "unitTypeCode": None,
                "unitPrice": _amount(unit),
                "totalPrice": _amount(total),
                "immediateDiscount": _amount(reduction),
            }
        )
    coupons = [-1.0 * rng.choice((1, 2, 2.5))] if rng.random() < 0.25 and len(lines) > 5 else []
    before = sum(line["totalPrice"] for line in lines)
    paid = round(before + sum(line["immediateDiscount"] for line in lines) + sum(coupons), 2)
    burned = round(min(cagnotte, paid), 2)
    vouchers = min(20.0, paid - burned) if rng.random() < 0.3 else 0.0
    card, code = rng.choice((("Carte PASS", "06"), ("Carte PASS", "06"), ("Carte bancaire", "04")))
    payments = [
        {"amount": _amount(amount), "choice": choice, "type": kind}
        for amount, choice, kind in (
            (paid - burned - vouchers, card, code),
            (vouchers, "Bons d'achat", "13"),
            (burned, "Cagnotte fidélité", "65"),
        )
        if round(amount, 2)
    ]
    return _receipt_document(rng, day, seq, lines, coupons, payments, vat_totals, rewards)


def _receipt_document(
    rng: random.Random,
    day: date,
    seq: int,
    lines: list[dict[str, Any]],
    coupons: list[float],
    payments: list[dict[str, Any]],
    vat_totals: dict[str, float],
    rewards: dict[str, float],
) -> dict[str, Any]:
    store = rng.randrange(len(STORES))
    number = f"1-1-{seq:04d}"
    key = day.strftime("%Y%m%d")
    before = sum(line["totalPrice"] for line in lines)
    immediate = sum(line["immediateDiscount"] for line in lines) + sum(coupons)
    return {
        "type": "receiptDetails",
        "id": f"{store}000000000000_{key}_{number}",
        "attributes": {
            "dateKey": key,
            "gln": f"{store}000000000000",
            "retalixCode": f"{store:04d}",
            "receiptLabel": f"{day:%d.%m.%y} {number}",
            "receiptNumber": number,
            "barcode": None,
            "storeName": STORES[store],
            "transactionDate": f"{day.isoformat()}T{rng.randint(9, 19):02d}:{rng.randint(0, 59):02d}:01",
            "totalPaidAmount": _amount(before + immediate),
            "totalAmountBeforeDiscount": _amount(before),
            "totalAmountImmediateDiscount": _amount(immediate),
            "totalAmountDeferredDiscount": _amount(sum(rewards.values())),
            "totalAmountVats": _amount(
                sum(v - v / (1 + float(rate) / 100) for rate, v in vat_totals.items())
            ),
            "loyaltyCardNumber": "0000000000000000000",
            "paymentInfo": payments,
            "products": {
                "product": lines,
                "coupon": [
                    {
                        "label": "Coupon Rem Caisse",
                        "quantity": 1,
                        "vatPercentage": "0.0",
                        "unitPrice": 0,
                        "totalPrice": 0,
                        "immediateDiscount": _amount(coupon),
                    }
                    for coupon in coupons
                ],
            },
            "rewardGroups": [
                {"groupName": name, "totalAmountWithVat": _amount(amount), "items": []}
                for name, amount in rewards.items()
            ],
            "vats": [],
        },
    }


def _refund_slip(rng: random.Random, day: date, bought: dict[str, Any]) -> dict[str, Any]:
    """Bring back the first line of a previous receipt."""
    line = dict(bought["attributes"]["products"]["product"][0])
    line["totalPrice"] = _amount(-(line["totalPrice"] + line["immediateDiscount"]))
    line["immediateDiscount"] = 0
    line["quantity"] = -line["quantity"]
    line["weight"] = -line["weight"] if line["weight"] else None
    back = [{"amount": line["totalPrice"], "choice": "payment.type.label.returned", "type": "06"}]
    vat = {line["vatPercentage"]: line["totalPrice"]}
    return _receipt_document(rng, day, 9000, [line], [], back, vat, {})


def _order_product(
    product: Product, index: int, unit: float, asked: int, got: int
) -> dict[str, Any]:
    ean = _ean(product)
    price = {
        "price": _amount(unit),
        "totalPrice": {
            "requested": _amount(unit * asked),
            "delivered": _amount(unit * got),
            "immediateDiscount": 0,
        },
    }
    return {
        "type": "product",
        "id": str(index),
        "attributes": {
            "ean": ean,
            "title": product.label,
            "brand": "DEMO",
            "category": "ALIMENTAIRE" if product.food else "HYGIENE",
            "isReturnableBag": product is BAG,
            "orderLineIndex": index,
            "quantity": {"requested": asked, "delivered": got},
            "offers": {ean: {"offer-1": {"type": "offer", "attributes": {"price": price}}}},
        },
        "relationships": [],
    }


def _ean(product: Product) -> str:
    return f"300000{(PRODUCTS.index(product) if product in PRODUCTS else 9999):07d}"


def _order(
    rng: random.Random, day: date, month_index: int, number: int, inflation: float, cancelled: bool
) -> dict[str, Any]:
    products: list[dict[str, Any]] = []
    charges: list[dict[str, Any]] = []
    total = discount = 0.0
    picks = [p for p in PRODUCTS if not p.by_weight and rng.random() < p.frequency]
    for index, product in enumerate(picks):
        unit = _price(product, month_index, inflation)
        if index == 1 and number % 3 == 0:
            # Multi-buy: zero units in the product list, the real ones in the charge.
            products.append(_order_product(product, index, unit, 0, 0))
            reduction = round(0.4 * unit, 2)
            total += 2 * unit - reduction
            discount += reduction
            charges.append(
                {
                    "amount": reduction,
                    "description": "Le 2ème à -40%",
                    "items": [
                        {
                            "gtin": _ean(product),
                            "quantity": {"requested": 2, "delivered": 2},
                            "price": {
                                "totalPrice": {
                                    "requested": _amount(2 * unit),
                                    "delivered": _amount(2 * unit),
                                }
                            },
                        }
                    ],
                }
            )
            continue
        requested = rng.choice((1, 1, 2, 3))
        # First line of every fourth order is short-delivered.
        delivered = requested - 1 if index == 0 and number % 4 == 0 else requested
        total += unit * delivered
        products.append(_order_product(product, index, unit, requested, delivered))
    products.append(_order_product(BAG, len(picks), BAG.price, 4, 0))
    total = round(total, 2)
    deposit = 0.7  # refundable bags: paid, but not part of the order total
    return {
        "attributes": {
            "orderNumber": str(number),
            "date": f"{day.isoformat()} 10:15:00",
            "serviceType": "PICKING_DRIVE",
            "deliveryChannel": "DRIVE",
            "orderStatus": "ANNULEE" if cancelled else "RECEPTIONNEE",
            "totalAmount": _amount(total),
            "immediateDiscountAmount": _amount(discount),
            "totalEarnedAmount": 0,
            "promotionCodes": [],
            "allowanceCharges": charges,
            "vatAt20": 0,
            "vatAt5": 0,
            "slot": {
                "dateBegin": f"{day.isoformat()} 16:30:00",
                "dateEnd": f"{day.isoformat()} 17:00:00",
            },
            "paymentInfos": [
                {
                    "amount": _amount(total + deposit),
                    "date": f"{day.isoformat()}T10:15",
                    "choice": "CB",
                }
            ],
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
    first_covered = months - 1 - loyalty_months
    for index, month in enumerate(_months(start, months)):
        last_day = monthrange(month.year, month.month)[1]
        # The second covered month has receipts but no loyalty operation at all.
        silent = index == first_covered + 1
        operations: list[dict[str, Any]] = []
        trips = rng.choice((4, 5, 6)) + (2 if month.month == 12 else 0)
        for seq, day in enumerate(sorted(rng.sample(range(1, last_day + 1), trips)), 1):
            when = month.replace(day=day)
            to_spend = cagnotte if cagnotte >= 5 and not silent else 0.0
            doc = _receipt(rng, when, index, seq, annual_inflation, to_spend)
            attributes = doc["attributes"]
            earned = attributes["totalAmountDeferredDiscount"]
            if silent or index in GAP_MONTHS:
                attributes["totalAmountDeferredDiscount"] = 0
                attributes["rewardGroups"] = []
            if silent:
                earned = 0
            if index < months - 18:
                del attributes["rewardGroups"]  # only recent receipts detail it
            burned = sum(p["amount"] for p in attributes["paymentInfo"] if p["type"] == "65")
            cagnotte = round(cagnotte + earned - burned, 2)
            write("receipts", f"receipt_{when:%Y%m%d}_{seq}", doc)
            if earned or burned:
                operations.append(
                    _operation(when, f"{seq:03d}", attributes["storeName"], earned, burned)
                )
            if rng.random() < 0.05:
                write("receipts", f"receipt_{when:%Y%m%d}_refund", _refund_slip(rng, when, doc))
        if index == first_covered + 3:  # a bonus that no receipt explains
            operations.append(_operation(month, "900", "CHALLENGE FIDELITE", 5, 0))
        for _ in range(rng.choice((0, 1, 1, 2))):
            order_number += 1
            when = month.replace(day=rng.randint(1, last_day))
            cancelled = order_number == 200_000_005
            write(
                "orders",
                f"order_{order_number}",
                _order(rng, when, index, order_number, annual_inflation, cancelled),
            )
        # The extractor stops before the current month: the last one is never covered.
        if first_covered <= index < months - 1:
            write(
                "loyalty",
                f"loyalty_{month:%Y%m}",
                {"_id": f"{month:%Y%m}", "history": operations},
            )
    return counts


def _operation(when: date, suffix: str, store: str, earned: float, burned: float) -> dict[str, Any]:
    return {
        "operationId": f"{when:%Y%m%d}{suffix}",
        "date": f"{when.isoformat()}T00:00:00+01:00",
        "store": store,
        "earned": earned,
        "burned": _amount(-burned),
        "canceled": False,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate a fictional Carrefour dataset.")
    parser.add_argument("--out", type=Path, default=Path("data/demo"))
    args = parser.parse_args()
    print(generate(args.out))
