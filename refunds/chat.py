"""Guided chat. Only the server's current quote can authorize a confirmation."""

import re
import secrets
import time
from dataclasses import asdict, dataclass, field

from refunds import intent
from refunds.payments import Payments
from refunds.policy import PROMPT_VERSION, Decision, Item, Order

REASONS = {
    "Changed my mind": "ordinary",
    "Arrived damaged": "damaged",
    "Wrong item received": "wrong",
}
SUPPORT = "Talk to support"
CONFIRM = "Confirm refund"
CHANGE = "Change reason"
VERSION = "tamarind-1"


def money(paise: int) -> str:
    return f"₹{paise // 100:,}.{paise % 100:02}"


def reason_from(text: str) -> str | None:
    """Only accept explicit choices or simple whole-utterance assertions."""
    phrase = text.casefold().strip(" .!")
    for label, reason in REASONS.items():
        if phrase == label.casefold():
            return reason
    if phrase in {"it arrived broken", "it arrived damaged", "arrived broken"}:
        return "damaged"
    if phrase in {"i received the wrong item", "wrong item"}:
        return "wrong"
    if phrase in {"i changed my mind", "ordinary"}:
        return "ordinary"
    return None


@dataclass
class Chat:
    orders: dict[str, Order]
    payments: Payments

    def respond(
        self,
        owner: str,
        state: dict,
        text: str,
        token: str | None,
        *,
        selected_sku: str | None = None,
    ) -> dict:
        return Turn(self, owner, state).respond(text, token, selected_sku)


@dataclass
class Turn:
    """One message and its evidence, isolated from other conversations."""

    chat: Chat
    owner: str
    state: dict
    evidence: dict = field(default_factory=dict)

    def __post_init__(self):
        self.evidence.update(version=VERSION, owner=self.owner)

    def answer(self, status: str, reply: str, choices=()) -> dict:
        return {
            "status": status,
            "reply": reply,
            "choices": list(choices),
            "evidence": self.evidence,
        }

    def handoff(self, message: str) -> dict:
        case = secrets.token_hex(8)
        self.state.clear()
        return {
            **self.answer("review", f"{message} Support case {case} is open."),
            "case": case,
        }

    def ask(self, prompt: str, choices=()) -> dict:
        self.state["misses"] = self.state.get("misses", 0) + 1
        if self.state["misses"] > 3:
            return self.handoff("I couldn't verify the request.")
        return self.answer("clarify", prompt, [*choices, SUPPORT])

    def confirm(self, quote: dict | None, token: str | None) -> dict:
        if (
            not quote
            or not quote.get("assessment")
            or token != quote["id"]
            or time.time() >= quote["expires"]
        ):
            return self.answer(
                "stale",
                "That quote is no longer valid. Please choose a reason again.",
                REASONS,
            )
        order = self.chat.orders[self.state["order"]]
        if order.customer_id != self.owner:
            self.state.clear()
            return self.answer("refused", "I couldn't find that order.")
        self.evidence.update(self.state, quote=quote)
        result = self.chat.payments.confirm(
            order,
            self.state["sku"],
            quote["reason"],
            quote["amount"],
            assessment=Decision(**quote["assessment"]),
        )
        self.evidence.update(key=result.key, amount=result.amount)
        self.state.clear()
        if result.status == "paid":
            return self.answer(
                "paid", f"Refunded {money(result.amount)}. {result.explanation}"
            )
        if result.status in {"review", "stale"}:
            return self.handoff(result.explanation)
        return self.answer("refused", result.explanation)

    def respond(self, text: str, token: str | None, selected_sku: str | None) -> dict:
        quote = self.state.pop("quote", None)
        if text in {SUPPORT, "Request cancellation review"}:
            self.evidence["request"] = dict(self.state)
            return self.handoff("A person can review this conversation.")
        if text == CONFIRM:
            return self.confirm(quote, token)
        ids = re.findall(r"\bTH-\d+\b", text.upper())
        if ids:
            self.state.clear()
            if len(ids) != 1:
                return self.ask("Please give one order number at a time.")
            candidate = self.chat.orders.get(ids[0])
            if not candidate or candidate.customer_id != self.owner:
                return self.answer("refused", "I couldn't find that order.", [SUPPORT])
            self.state["order"] = candidate.id

        if "order" not in self.state:
            return self.ask("Which order? Enter an ID like TH-1001.")
        order = self.chat.orders[self.state["order"]]
        self.evidence.update(order=order.id, days=order.days, delivery=order.status)
        items = {item.name: item for item in order.items}
        if selected_sku is not None:
            if not any(item.sku == selected_sku for item in order.items):
                return self.handoff("Support needs to verify the selected item.")
            self.state["sku"] = selected_sku
        elif len(order.items) == 1:
            self.state["sku"] = order.items[0].sku
        elif len(items) != len(order.items):
            return self.handoff("Support needs to identify the exact line.")
        elif text in items:
            self.state.pop("reason", None)
            self.state.update(sku=items[text].sku, misses=0)
        elif "sku" not in self.state:
            return self.ask("Which item would you like to return?", items)
        item = next(i for i in order.items if i.sku == self.state["sku"])
        self.evidence.update(sku=item.sku, paid=item.paid, final_sale=item.final_sale)
        if item.sku in self.chat.payments.refunded_skus(order):
            self.evidence.update(rule="R7", amount=0, already_refunded=True)
            return self.answer(
                "refused",
                f"{item.name} was already refunded. Each item can only be refunded once.",
                [SUPPORT],
            )
        if text == CHANGE:
            self.state.pop("reason", None)
            self.state["misses"] = 0
        reason = reason_from(text)
        if not reason:
            choices = list(REASONS)
            if text.upper() not in ids and text != CHANGE and text not in items:
                suggestion = intent.suggest(text)
                self.evidence.update(
                    model=intent.active_model(),
                    prompt=intent.active_prompt_version(),
                    suggestion=suggestion,
                )
                if suggestion in REASONS.values():
                    choices.sort(key=lambda label: REASONS[label] != suggestion)
                    return self.ask(
                        f"Did you mean “{choices[0]}”? Choose the correct reason.",
                        choices,
                    )
            return self.ask(f"What happened with {item.name}?", choices)
        self.state["misses"] = 0
        if self.state.get("reason", reason) != reason:
            return self.handoff("The reported reasons differ.")
        self.state["reason"] = reason
        return self.decide(order, item, reason)

    def decide(self, order: Order, item: Item, reason: str) -> dict:
        decision = self.chat.payments.quote(order, item.sku, reason)
        self.evidence.update(
            reason=reason,
            rule=decision.rule,
            amount=decision.amount,
            shipping=decision.shipping,
            explanation=decision.explanation,
            model=intent.active_model(),
            prompt=PROMPT_VERSION,
            verdict=decision.verdict,
            snapshot=decision.snapshot,
        )
        if decision.status == "review":
            return self.handoff(
                decision.explanation
                + (
                    f" Requested amount {money(decision.amount)}."
                    if decision.amount
                    else ""
                )
            )
        if decision.status == "refused":
            choices = [SUPPORT]
            if order.status == "processing":
                choices = ["Request cancellation review"]
            return self.answer("refused", decision.explanation, choices)
        self.state["quote"] = {
            "id": secrets.token_urlsafe(20),
            "amount": decision.amount,
            "reason": reason,
            "expires": time.time() + 300,
            "assessment": asdict(decision),
        }
        label = next(k for k, v in REASONS.items() if v == reason)
        summary = (
            f"{order.id} · {item.name} · {label}. Refund {money(decision.amount)} "
            f"(includes {money(decision.shipping)} shipping). Confirm within five minutes?"
        )
        return {
            **self.answer("quote", summary, [CONFIRM, CHANGE, SUPPORT]),
            "quote_id": self.state["quote"]["id"],
        }
