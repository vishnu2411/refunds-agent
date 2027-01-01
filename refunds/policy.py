"""Tamarind policy. All monetary values in domain objects are integer paise."""

import json
import re
from dataclasses import dataclass, replace
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from typing import Literal

from refunds import intent

SEED = Path(__file__).resolve().parents[1] / "orders.json"
POLICY = SEED.with_name("refund-policy.md")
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
    verdict: str | None = None
    snapshot: str = ""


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
    exceptional = reason in ("damaged", "wrong")
    original_shipping_used = shipping_used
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
    policy = policy_text()
    prior = sum(history.values()) + prior_paise
    facts = {
        "delivery": order.status,
        "days": order.days,
        "final_sale": item.final_sale,
        "reason": reason,
        "paid_paise": item.paid,
        "shipping_paise": shipping,
        "refund_paise": amount,
        "cumulative_paise": prior + amount,
    }
    verdict = assess(policy, facts) if policy else None
    return replace(
        interpret(verdict, policy, facts),
        snapshot=snapshot(
            order, sku, reason, prior_paise, original_shipping_used, policy
        ),
    )


PROMPT_VERSION = "eligibility-1"
VERDICTS = (
    "quote_standard",
    "quote_exception",
    "refuse_window",
    "refuse_final",
    "refuse_delivery",
    "review_conflict",
    "review_limit",
    "review",
)
INSTRUCTIONS = """Apply the following merchant policy to the supplied JSON facts.
Choose exactly one verdict. Use quote_standard for eligible ordinary returns,
quote_exception for eligible arrival damage or wrong goods, refuse_window for
expired requests, refuse_final for final sale, refuse_delivery for undelivered.
Use review_conflict for final-sale damage or wrong goods. Evaluate the approval
threshold against cumulative_paise including shipping (100 paise per INR).
Use review_limit when approval is needed. Day limits are inclusive. When facts
are missing or uncertain use review. Never generate a payment or an amount.
"""


def policy_text() -> str:
    try:
        return POLICY.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return ""


def assess(policy: str, facts: dict) -> str | None:
    return intent.classify(
        json.dumps(facts), INSTRUCTIONS + policy, "verdict", VERDICTS
    )


def snapshot(
    order: Order, sku: str, reason: str, prior: int, shipping_used: bool, policy: str
) -> str:
    # Server-side freshness check, never accepted as customer input.
    return sha256(
        repr(
            (order, sku, reason, prior, shipping_used, policy, PROMPT_VERSION)
        ).encode()
    ).hexdigest()


def interpret(verdict: str | None, policy: str, facts: dict) -> Decision:
    """Only a model quote may proceed. Inconsistent evidence always goes to review."""
    review = Decision(
        "review",
        0,
        0,
        "review",
        "I couldn't verify eligibility. A person must review this request.",
        verdict,
    )
    if not verdict or verdict == "review":
        return review
    # Read the numeric ceilings from the merchant document. Fail closed on format changes.
    windows = re.findall(r"\b(\d+) days\b", policy)
    caps = re.findall(r"₹([0-9,]+)", policy)
    if len(windows) != 2 or len(caps) != 1 or not caps[0].replace(",", "").isdigit():
        return review
    exceptional = facts["reason"] != "ordinary"
    limit = int(windows[int(exceptional)])
    cap = int(caps[0].replace(",", "")) * 100
    days = facts["days"]
    if verdict == "refuse_delivery" and facts["delivery"] != "delivered":
        message = "Undelivered orders cannot be refunded."
        if facts["delivery"] == "processing":
            message += " Support can help cancel this unshipped order."
        return Decision("refused", 0, 0, "R5", message, verdict)
    if facts["delivery"] != "delivered" or days is None or days < 0:
        return review
    if facts["final_sale"]:
        if verdict == "refuse_final" and not exceptional:
            return Decision(
                "refused", 0, 0, "R4", "Final-sale items cannot be refunded.", verdict
            )
        if verdict == "review_conflict" and exceptional:
            return Decision(
                "review",
                0,
                0,
                "R3/R4",
                "Support must review this final-sale claim.",
                verdict,
            )
        return review
    if days > limit:
        if verdict == "refuse_window":
            return Decision(
                "refused",
                0,
                0,
                "R3" if exceptional else "R1",
                f"Delivered {days} days ago, outside the {limit}-day refund window.",
                verdict,
            )
        return review
    amount, shipping = facts["refund_paise"], facts["shipping_paise"]
    if facts["cumulative_paise"] > cap:
        return Decision(
            "review",
            amount,
            shipping,
            "R6",
            f"Total refunds on this order exceed ₹{cap // 100:,} and require human approval.",
            verdict,
        )
    if verdict != ("quote_exception" if exceptional else "quote_standard"):
        return review
    return Decision(
        "quote",
        amount,
        shipping,
        "R3" if exceptional else "R1/R2",
        f"Eligible under the {limit}-day policy.",
        verdict,
    )
