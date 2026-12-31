"""Tamarind policy. All monetary values in domain objects are integer paise."""

import json
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Literal

SEED = Path(__file__).resolve().parents[1] / "orders.json"
APPROVAL_LIMIT = 500_000
REASONS = ("ordinary", "damaged", "wrong")


@dataclass(frozen=True)
class Item:
    sku: str
    name: str
    paid: int
    final_sale: bool


@dataclass(frozen=True)
class Order:
    id: str
    customer_id: str
    status: str
    days: int | None
    shipping: int
    items: tuple[Item, ...]
    refunds: tuple[tuple[str, int], ...] = ()


@dataclass(frozen=True)
class Decision:
    status: Literal["quote", "refused", "review"]
    amount: int
    shipping: int
    rule: str
    explanation: str


def _paise(value: int | Decimal) -> int:
    if type(value) not in (int, Decimal) or not 0 <= value <= 10**15:
        raise ValueError("Expected a non-negative INR amount within storage range")
    numerator, denominator = value.as_integer_ratio()
    amount, remainder = divmod(numerator * 100, denominator)
    if remainder:
        raise ValueError("Fractional paise are unsupported")
    return amount


def _text(value: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Expected nonempty text")
    return value


def _order(row: dict) -> Order:
    items = tuple(
        Item(_text(i["sku"]), _text(i["name"]), _paise(i["paid"]), i["final_sale"])
        for i in row["items"]
    )
    skus = {i.sku for i in items}
    if (
        not items
        or len(skus) != len(items)
        or any(type(i.final_sale) is not bool for i in items)
    ):
        raise ValueError("Expected unique lines with explicit final-sale flags")
    refunds = tuple((_text(r["sku"]), _paise(r["amount"])) for r in row["refunds"])
    refunded = {sku for sku, _ in refunds}
    if len(refunded) != len(refunds) or not refunded <= skus:
        raise ValueError("Invalid historical refund identity")
    if row["status"] not in ("processing", "shipped", "delivered"):
        raise ValueError("Unknown order status")
    days = row["delivered_days_ago"]
    if days is not None and type(days) is not int:
        raise ValueError("Delivery age must be an integer or null")
    return Order(
        _text(row["id"]),
        _text(row["customer_id"]),
        row["status"],
        days,
        _paise(row["shipping_paid"]),
        items,
        refunds,
    )


def load_orders(path: Path = SEED) -> dict[str, Order]:
    """Project trusted facts only. Never forward checkout instructions or list prices."""
    data = json.loads(path.read_text(encoding="utf-8"), parse_float=Decimal)
    customers = {_text(c["id"]) for c in data["customers"]}
    if data["currency"] != "INR" or len(customers) != len(data["customers"]):
        raise ValueError("Expected INR and unique customer IDs")
    orders = {}
    for row in data["orders"]:
        order = _order(row)
        if order.id in orders or order.customer_id not in customers:
            raise ValueError("Duplicate order or unknown owner")
        orders[order.id] = order
    return orders


def decide(
    order: Order,
    sku: str,
    reason: str,
    prior_paise: int = 0,
    shipping_used: bool = False,
) -> Decision:
    """Evaluate one owned line. prior_paise excludes historical fixture refunds."""
    item = next((i for i in order.items if i.sku == sku), None)
    if item is None or reason not in REASONS:
        return Decision(
            "review", 0, 0, "input", "Please verify the item and reason with support."
        )
    history = dict(order.refunds)
    if sku in history:
        return Decision("refused", 0, 0, "R7", "This item has already been refunded.")
    if order.status != "delivered":
        message = "Undelivered orders cannot be refunded."
        if order.status == "processing":
            message += " Support can help cancel this unshipped order."
        return Decision("refused", 0, 0, "R5", message)
    exceptional = reason in ("damaged", "wrong")
    if item.final_sale:
        if exceptional:
            return Decision(
                "review", 0, 0, "R3/R4", "Support must review this final-sale claim."
            )
        return Decision("refused", 0, 0, "R4", "Final-sale items cannot be refunded.")
    if order.days is None or order.days < 0:
        return Decision("review", 0, 0, "R1", "Support must verify the delivery date.")
    limit = 90 if exceptional else 30
    if order.days > limit:
        return Decision(
            "refused",
            0,
            0,
            "R3" if exceptional else "R1",
            f"Delivered {order.days} days ago, outside the {limit}-day refund window.",
        )

    # Historical rows lack a shipping field. Only infer full shipping or none.
    if (
        type(prior_paise) is not int
        or prior_paise < 0
        or type(shipping_used) is not bool
    ):
        raise ValueError("Invalid settlement history")
    for line in order.items:
        if line.sku in history:
            extra = history[line.sku] - line.paid
            if extra not in (0, order.shipping):
                return Decision(
                    "review", 0, 0, "R7", "Support must verify earlier payments."
                )
            shipping_used = shipping_used or extra > 0

    shipping = order.shipping if exceptional and not shipping_used else 0
    amount = item.paid + shipping
    if amount <= 0:
        return Decision(
            "review", 0, 0, "R2", "No positive refund amount. Support must review."
        )
    if sum(history.values()) + prior_paise + amount > APPROVAL_LIMIT:
        return Decision(
            "review",
            amount,
            shipping,
            "R6",
            "Total refunds on this order would exceed ₹5,000 and require human approval.",
        )
    if exceptional:
        message = "Eligible within 90 days. Shipping is refunded once per order."
        return Decision("quote", amount, shipping, "R3", message)
    return Decision(
        "quote", amount, 0, "R1/R2", "Eligible within 30 days, excluding shipping."
    )
