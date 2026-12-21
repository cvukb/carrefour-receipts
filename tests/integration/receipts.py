"""Fictional receipts in the format of the source, to build small databases."""

import json
from pathlib import Path


def receipt(day: str, *, lines, paid, before, immediate=0, coupons=(), deferred=0, payments=()):
    """One receipt; ``lines``: label, VAT, quantity, weight, total, discount."""
    return {
        "id": f"s_{day}_{paid}",
        "attributes": {
            "dateKey": day,
            "storeName": "S",
            "transactionDate": f"{day[:4]}-{day[4:6]}-{day[6:]}T23:30:01",
            "totalPaidAmount": paid,
            "totalAmountBeforeDiscount": before,
            "totalAmountImmediateDiscount": immediate,
            "totalAmountDeferredDiscount": deferred,
            "paymentInfo": [
                {"choice": c, "type": "0", "amount": a} for c, a in payments or [("CB", paid)]
            ],
            "products": {
                "product": [
                    {
                        "label": label,
                        "vatPercentage": vat,
                        "quantity": quantity,
                        "weight": weight,
                        "unitPrice": total,
                        "totalPrice": total,
                        "immediateDiscount": discount,
                    }
                    for label, vat, quantity, weight, total, discount in lines
                ],
                "coupon": [{"label": "Coupon", "immediateDiscount": c} for c in coupons],
            },
        },
    }


def write(directory: Path, docs) -> None:
    """One JSON file per document, as the extraction leaves them."""
    directory.mkdir(parents=True, exist_ok=True)
    for number, doc in enumerate(docs):
        (directory / f"{number}.json").write_text(json.dumps(doc), encoding="utf-8")
