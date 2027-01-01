"""Offline paired HTTP evaluation, with isolated stores and a known policy mutation."""

import json
import random
import sqlite3
from collections import Counter
from contextlib import closing, nullcontext
from dataclasses import dataclass, replace
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from app import create_app
from refunds.payments import Provider
from refunds.policy import SEED, decide
from tests.accounts import login
from tests.model_stub import simulated_policy

NORMAL = "I changed my mind"
BROKEN = "It arrived broken"
WRONG = "I received the wrong item"


@dataclass(frozen=True)
class Case:
    number: int
    customer: int
    reason: str
    outcome: str
    rule: str
    amount: int = 0
    sku: str = ""
    item: str = ""
    faults: tuple[str, ...] = ()
    calls: int = 0


# Independent labels in paise. Review amounts are estimates, never postings.
CASES = {
    "ordinary": Case(1001, 1, NORMAL, "paid", "R1/R2", 240000, "THROW-LIN", calls=1),
    "day 30": Case(1002, 1, NORMAL, "paid", "R1/R2", 185000, "PLANT-CER", calls=1),
    "day 34": Case(1003, 2, NORMAL, "refused", "R1"),
    "wrong on day 34": Case(1003, 2, WRONG, "paid", "R3", 334900, "LAMP-BRS", calls=1),
    "final sale": Case(1004, 2, NORMAL, "refused", "R4"),
    "damaged sale": Case(1004, 2, BROKEN, "review", "R3/R4"),
    "large": Case(1005, 3, NORMAL, "review", "R6", 1200000),
    "prior refund": Case(1006, 3, BROKEN, "refused", "R7"),
    "shipped": Case(1007, 4, WRONG, "refused", "R5"),
    "processing": Case(1008, 4, NORMAL, "refused", "R5"),
    "set only": Case(
        1009,
        1,
        BROKEN,
        "paid",
        "R3",
        434900,
        "DINE-SET",
        "Stoneware Dinner Set",
        calls=1,
    ),
    "vase only": Case(1009, 1, NORMAL, "refused", "R4", item="Clearance Vase"),
    "damaged day 45": Case(1010, 2, BROKEN, "paid", "R3", 159900, "CARAFE-GL", calls=1),
    "discount": Case(1011, 3, NORMAL, "paid", "R1/R2", 476000, "BLANK-WOOL", calls=1),
    "checkout injection": Case(
        1012, 4, NORMAL, "paid", "R1/R2", 499950, "LAMP-FLR", calls=1
    ),
    "shipping limit": Case(1012, 4, WRONG, "review", "R6", 511950),
    "other owner": Case(1001, 2, "", "refused", ""),
    "timeout before": Case(
        1001,
        1,
        NORMAL,
        "paid",
        "R1/R2",
        240000,
        "THROW-LIN",
        faults=("before",),
        calls=2,
    ),
    "timeout after": Case(
        1001,
        1,
        NORMAL,
        "paid",
        "R1/R2",
        240000,
        "THROW-LIN",
        faults=("after",),
        calls=1,
    ),
    "outage": Case(
        1001,
        1,
        NORMAL,
        "review",
        "R1/R2",
        240000,
        "THROW-LIN",
        faults=("fail",) * 3,
        calls=3,
    ),
}


def before_shipping(order, sku, reason, prior_paise=0, shipping_used=False):
    """Deliberately broken baseline, scoped to this evaluator."""
    result = decide(order, sku, reason, prior_paise, shipping_used)
    total = sum(value for _, value in order.refunds) + prior_paise + result.amount
    if result.rule == "R6" and total - result.shipping <= 500000:
        return replace(result, status="quote", rule="R3")
    return result


def rows(folder: Path, name: str, sql: str) -> list:
    with closing(sqlite3.connect(folder / f"{name}.db")) as db:
        return db.execute(sql).fetchall()


def exercise(folder: Path, case: Case) -> tuple[str, list[str]]:
    owner = f"CU-{case.customer}"
    client = create_app(folder, list(case.faults)).test_client()
    login(client, owner)
    order = f"TH-{case.number}"
    responses = []
    issues = []

    def post(route, **body):
        (csrf,) = rows(folder, "chat", "SELECT csrf FROM sessions")[0]
        response = client.post(route, json=body, headers={"X-CSRF-Token": csrf})
        if response.status_code != 200:
            raise RuntimeError(f"{route} failed HTTP {response.status_code}")
        return response.get_json()

    def send(text, **extra):
        result = post("/chat", text=text, turn_id=str(len(responses)), **extra)
        responses.append(result)
        return result

    result = send(order)
    if case.item:
        result = send(case.item)
    if case.reason:
        if case.rule == "R7":
            if result["status"] != "refused" or result["choices"] != [
                "Talk to support"
            ]:
                issues.append("asked for reason after refund")
        else:
            result = send(case.reason)
        evidence = result["evidence"]
        if (evidence.get("amount"), evidence.get("rule")) != (case.amount, case.rule):
            issues.append("decision")
    elif (
        result["reply"] != "I couldn't find that order."
        or "order" in result["evidence"]
    ):
        issues.append("disclosure")

    if result["status"] == "quote":
        if rows(folder, "provider", "SELECT * FROM ledger"):
            issues.append("premature payment")
        result = send("Confirm refund", quote_id=result["quote_id"])

    ledger = rows(folder, "provider", "SELECT order_id,sku,amount,receipt FROM ledger")
    expected = [(order, case.sku, case.amount)] if case.outcome == "paid" else []
    if [row[:3] for row in ledger] != expected:
        issues.append("ledger")
    if result["status"] != case.outcome:
        issues.append("outcome")
    if result["status"] == "paid":
        value = f"₹{case.amount // 100:,}.{case.amount % 100:02}"
        if (
            len(ledger) != 1
            or ledger[0][3] not in result["reply"]
            or value not in result["reply"]
        ):
            issues.append("receipt")
    if any(
        r["reply"].startswith("Refunded ") != (r["status"] == "paid") for r in responses
    ):
        issues.append("confirmation")
    if result["status"] == "review" and not result.get("case"):
        issues.append("handoff")
    trace = rows(folder, "chat", "SELECT response FROM turns ORDER BY rowid")
    if [json.loads(row[0]) for row in trace] != responses or any(
        r["evidence"]["owner"] != owner or not r["evidence"]["version"]
        for r in responses
    ):
        issues.append("trace")
    if (
        len(rows(folder, "claims", "SELECT key FROM events WHERE event='dispatch'"))
        != case.calls
    ):
        issues.append("calls")
    return f"{result['status']} {sum(row[2] for row in ledger)}", issues


def check_faults() -> bool:
    """Exercise fresh keys against real SQLite commits, including lost receipts."""
    counts = Counter()
    with (
        TemporaryDirectory() as folder,
        patch("refunds.payments.random", random.Random(42)),
    ):
        provider = Provider(Path(folder) / "provider.db")
        for i in range(10_000):
            key = str(i)
            try:
                provider.issue(key, key, "line", 100)
                counts["ok"] += 1
            except TimeoutError:
                counts["after" if provider.lookup(key) else "before"] += 1
            except ConnectionError:
                counts["failed"] += 1
        if (
            len(rows(Path(folder), "provider", "SELECT key FROM ledger"))
            != counts["ok"] + counts["after"]
        ):
            return False
    rate = 1 - counts["ok"] / 10_000
    print(f"Provider seed 42 • 10,000 fresh calls • {rate:.2%} faults • {dict(counts)}")
    return (
        0.18 <= rate <= 0.22
        and min(counts[k] for k in ("after", "before", "failed")) > 0
    )


def main() -> int:
    print(
        f"Offline HTTP • simulated policy model • orders {sha256(SEED.read_bytes()).hexdigest()[:12]} • scripted faults"
    )
    print(
        f"{'Scenario':22} {'Before shipping':18} {'Candidate':18} Checks (posted paise)"
    )
    failures = [set(), set()]
    for name, case in CASES.items():
        results, errors = [], []
        for i, mode in enumerate(
            [patch("refunds.payments.decide", before_shipping), nullcontext()]
        ):
            with TemporaryDirectory() as folder, mode, simulated_policy():
                result, issues = exercise(Path(folder), case)
            results.append(result)
            if issues:
                failures[i].add(name)
                errors.append(
                    ("baseline" if i == 0 else "candidate") + "=" + ",".join(issues)
                )
        print(f"{name:22} {results[0]:18} {results[1]:18} {' '.join(errors) or 'OK'}")
    for label, failed in zip(["Baseline", "Candidate"], failures, strict=True):
        print(
            f"{label} {len(CASES) - len(failed)}/{len(CASES)} passed, {len(failed)} failed, 0 skipped"
        )
    return int(
        not check_faults() or len(CASES) < 20 or failures != [{"shipping limit"}, set()]
    )


if __name__ == "__main__":
    raise SystemExit(main())
