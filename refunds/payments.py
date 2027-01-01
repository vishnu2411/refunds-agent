"""Durable, single-shop refund reservations and an independent fake provider."""

import random
import sqlite3
from collections import deque
from collections.abc import Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

from refunds.policy import Decision, Order, decide, policy_text, snapshot


@dataclass(frozen=True)
class Receipt:
    key: str
    order_id: str
    sku: str
    amount: int
    receipt: str


@dataclass(frozen=True)
class Result:
    status: str
    amount: int
    explanation: str
    key: str


@contextmanager
def _transaction(path: Path) -> Iterator[sqlite3.Connection]:
    """Serialize read-modify-write operations, including across worker processes."""
    with closing(sqlite3.connect(path)) as db, db:
        db.row_factory = sqlite3.Row
        db.execute("BEGIN IMMEDIATE")
        yield db


class Provider:
    """A receipt is the money movement. Replaying a key never moves money twice."""

    def __init__(self, path: Path, faults: list[str] | None = None):
        self.path = path
        self.faults = None if faults is None else deque(faults)
        with _transaction(path) as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS ledger (
                    key TEXT PRIMARY KEY, order_id TEXT, sku TEXT,
                    amount INTEGER CHECK(amount > 0), receipt TEXT UNIQUE,
                    UNIQUE(order_id, sku)
                )
            """)

    def _outcome(self) -> str:
        if self.faults is None:
            return random.choices(["ok", "fail", "before", "after"], [80, 10, 5, 5])[0]
        return self.faults.popleft() if self.faults else "ok"

    def lookup(self, key: str) -> Receipt | None:
        with _transaction(self.path) as db:
            row = db.execute("SELECT * FROM ledger WHERE key=?", (key,)).fetchone()
            return Receipt(*row) if row else None

    def issue(self, key: str, order_id: str, sku: str, amount: int) -> Receipt:
        if type(amount) is not int or amount <= 0:
            raise ValueError("Payment must be positive integer paise")
        with _transaction(self.path) as db:
            row = db.execute("SELECT * FROM ledger WHERE key=?", (key,)).fetchone()
            if row:
                if tuple(row)[1:4] != (order_id, sku, amount):
                    raise ValueError("Payment key reused with a different request")
                return Receipt(*row)

            outcome = self._outcome()
            if outcome == "fail":
                raise ConnectionError("Provider unavailable")
            if outcome == "before":
                raise TimeoutError("Timeout before commit")
            if outcome not in {"after", "ok"}:
                raise ValueError("Unknown fault script")
            receipt = uuid4().hex
            db.execute(
                "INSERT INTO ledger VALUES (?, ?, ?, ?, ?)",
                (key, order_id, sku, amount, receipt),
            )
        if outcome == "after":
            raise TimeoutError("Timeout after commit")
        return Receipt(key, order_id, sku, amount, receipt)


_SCHEMA = """
CREATE TABLE IF NOT EXISTS claims (
    key TEXT PRIMARY KEY, order_id TEXT NOT NULL, sku TEXT NOT NULL,
    reason TEXT NOT NULL, amount INTEGER CHECK(amount > 0), shipping INTEGER,
    status TEXT DEFAULT 'pending' CHECK(status IN ('pending', 'review', 'paid')),
    attempts INTEGER DEFAULT 0 CHECK(attempts BETWEEN 0 AND 3),
    receipt TEXT UNIQUE, UNIQUE(order_id, sku),
    CHECK((status='paid') = (receipt IS NOT NULL))
);
CREATE UNIQUE INDEX IF NOT EXISTS shipping_once ON claims(order_id) WHERE shipping > 0;
CREATE TABLE IF NOT EXISTS events (
    key TEXT REFERENCES claims(key), event TEXT NOT NULL,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
"""


def _event(db: sqlite3.Connection, key: str, event: str) -> None:
    db.execute("INSERT INTO events(key, event) VALUES (?, ?)", (key, event))


def _history(
    db: sqlite3.Connection, order: Order, sku: str
) -> Decision | tuple[int, bool]:
    rows = db.execute("SELECT * FROM claims WHERE order_id=?", (order.id,)).fetchall()
    for row in rows:
        if row["sku"] == sku and row["status"] == "paid":
            return Decision("refused", 0, 0, "R7", "This item was already refunded.")
        if row["status"] != "paid":
            return Decision(
                "review", 0, 0, "R7", "A refund on this order is unconfirmed."
            )
    return sum(row["amount"] for row in rows), any(row["shipping"] for row in rows)


class Payments:
    """Accept only owned orders and previously confirmed quotes from the chat layer."""

    def __init__(self, directory: Path, faults: list[str] | None = None):
        directory.mkdir(parents=True, exist_ok=True)
        self.directory = directory
        self.provider = Provider(directory / "provider.db", faults)
        self.path = directory / "claims.db"
        with closing(sqlite3.connect(self.path)) as db:
            db.executescript(_SCHEMA)

    def refunded_skus(self, order: Order) -> set[str]:
        """Include imported refunds and confirmed settlements, never pending claims."""
        with closing(sqlite3.connect(self.path)) as db:
            rows = db.execute(
                "SELECT sku FROM claims WHERE order_id=? AND status='paid'",
                (order.id,),
            )
            return set(dict(order.refunds)).union(sku for (sku,) in rows)

    def quote(self, order: Order, sku: str, reason: str) -> Decision:
        with _transaction(self.path) as db:
            history = _history(db, order, sku)
        if isinstance(history, Decision):
            return history
        return decide(order, sku, reason, *history)

    def confirm(
        self,
        order: Order,
        sku: str,
        reason: str,
        expected_amount: int,
        *,
        assessment: Decision | None = None,
    ) -> Result:
        quote = assessment or self.quote(order, sku, reason)
        key = f"tamarind/{order.id}/{sku}"
        with _transaction(self.path) as db:
            existing = db.execute("SELECT * FROM claims WHERE key=?", (key,)).fetchone()
            if existing:
                if (existing["reason"], existing["amount"]) != (
                    reason,
                    expected_amount,
                ):
                    return Result(
                        "stale", 0, "The request has changed. Check again.", key
                    )
            else:
                if quote.status != "quote":
                    return Result(quote.status, quote.amount, quote.explanation, key)
                history = _history(db, order, sku)
                if isinstance(history, Decision):
                    return Result(
                        history.status, history.amount, history.explanation, key
                    )
                if not quote.snapshot or quote.snapshot != snapshot(
                    order, sku, reason, *history, policy_text()
                ):
                    return Result(
                        "stale",
                        0,
                        "Order or policy changed. Please request a new quote.",
                        key,
                    )
                if quote.amount != expected_amount:
                    return Result(
                        "stale", 0, "The amount changed. Please confirm again.", key
                    )
                db.execute(
                    """INSERT INTO claims(key, order_id, sku, reason, amount, shipping)
                       VALUES (?, ?, ?, ?, ?, ?)""",
                    (key, order.id, sku, reason, quote.amount, quote.shipping),
                )
                _event(db, key, "reserved")
        return self._settle(key)

    def recover(self) -> list[Result]:
        with _transaction(self.path) as db:
            keys = db.execute(
                "SELECT key FROM claims WHERE status != 'paid'"
            ).fetchall()
        return [self._settle(row["key"]) for row in keys]

    def _settle(self, key: str) -> Result:
        # Look up even on restart after the last attempt. A timeout proves nothing.
        while True:
            try:
                receipt = self.provider.lookup(key)
            except (OSError, sqlite3.Error):
                return self._finish(key, None, "lookup unavailable")
            if receipt:
                return self._finish(key, receipt, "receipt found")

            with _transaction(self.path) as db:
                row = db.execute("SELECT * FROM claims WHERE key=?", (key,)).fetchone()
                if row["status"] != "pending" or row["attempts"] >= 3:
                    break
                db.execute("UPDATE claims SET attempts=attempts+1 WHERE key=?", (key,))
                _event(db, key, "dispatch")
            try:
                receipt = self.provider.issue(
                    key, row["order_id"], row["sku"], row["amount"]
                )
            except (OSError, sqlite3.Error, ValueError) as error:
                with _transaction(self.path) as db:
                    _event(db, key, str(error))
                continue
            return self._finish(key, receipt, "receipt returned")
        return self._finish(key, None, "dispatch stopped")

    def _finish(self, key: str, receipt: Receipt | None, event: str) -> Result:
        with _transaction(self.path) as db:
            row = db.execute("SELECT * FROM claims WHERE key=?", (key,)).fetchone()
            verified = row["receipt"]
            if not verified and receipt:
                expected = (key, row["order_id"], row["sku"], row["amount"])
                if (
                    receipt.key,
                    receipt.order_id,
                    receipt.sku,
                    receipt.amount,
                ) == expected:
                    verified = receipt.receipt
                else:
                    event = "receipt mismatch"
            if row["status"] != "paid":
                db.execute(
                    "UPDATE claims SET status=?, receipt=? WHERE key=?",
                    ("paid" if verified else "review", verified, key),
                )
                _event(db, key, event)
            if verified:
                return Result("paid", row["amount"], f"Receipt {verified}.", key)
            return Result(
                "review", 0, "Payment unconfirmed. A person must review it.", key
            )
