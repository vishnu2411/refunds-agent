import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from refunds.payments import Payments
from refunds.policy import load_orders
from tests.model_stub import simulated_policy


class PaymentTests(TestCase):
    def setUp(self):
        self.enterContext(simulated_policy())
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)
        self.order = load_orders()["TH-1001"]
        self.request = (self.order, "THROW-LIN", "ordinary", 240000)
        self.payments = Payments(self.directory, [])

    def ledger(self):
        with closing(sqlite3.connect(self.directory / "provider.db")) as db:
            return db.execute("SELECT amount FROM ledger").fetchall()

    def test_provider_replay_and_mismatch(self):
        provider = self.payments.provider
        for invalid in (0, -1, True, 1.5):
            with self.assertRaises(ValueError):
                provider.issue("key", "order", "sku", invalid)
        receipt = provider.issue("key", "order", "sku", 100)
        self.assertEqual(provider.issue("key", "order", "sku", 100), receipt)
        with self.assertRaises(ValueError):
            provider.issue("key", "order", "sku", 101)
        self.assertEqual(self.ledger(), [(100,)])

    def test_seed_history_and_approval_cannot_be_bypassed(self):
        orders = load_orders()
        for order_id, outcome in [("TH-1006", "refused"), ("TH-1005", "review")]:
            order = orders[order_id]
            line = order.items[0]
            result = self.payments.confirm(order, line.sku, "ordinary", line.paid)
            self.assertEqual(result.status, outcome)
        self.assertEqual(self.ledger(), [])

    def test_stale_amount_and_changed_request(self):
        request = (*self.request[:3], 1)
        self.assertEqual(self.payments.confirm(*request).status, "stale")
        self.assertEqual(self.ledger(), [])
        self.payments.confirm(*self.request)
        self.assertEqual(self.payments.confirm(*request).status, "stale")
        self.assertEqual(self.ledger(), [(240000,)])

    def test_all_three_faults_then_lookup(self):
        payments = Payments(self.directory, ["fail", "before", "after"])
        result = payments.confirm(*self.request)
        self.assertEqual(result.status, "paid")
        self.assertIn(payments.provider.lookup(result.key).receipt, result.explanation)
        self.assertEqual(self.ledger(), [(240000,)])

    def test_exhaustion_survives_restart_without_new_dispatch(self):
        payments = Payments(self.directory, ["fail"] * 3)
        result = payments.confirm(*self.request)
        self.assertEqual((result.status, result.amount), ("review", 0))
        restarted = Payments(self.directory, [])
        self.assertEqual(restarted.recover(), [result])
        self.assertEqual(restarted.confirm(*self.request), result)
        self.assertEqual(restarted.quote(*self.request[:3]).status, "review")
        self.assertEqual(self.ledger(), [])

    def test_restart_before_and_after_provider_commit(self):
        with (
            patch.object(self.payments.provider, "issue", side_effect=SystemExit),
            self.assertRaises(SystemExit),
        ):
            self.payments.confirm(*self.request)
        self.assertEqual(self.ledger(), [])
        with (
            patch.object(self.payments, "_finish", side_effect=SystemExit),
            self.assertRaises(SystemExit),
        ):
            self.payments.recover()
        self.assertEqual(self.ledger(), [(240000,)])
        restarted = Payments(self.directory, [])
        self.assertEqual(restarted.recover()[0].status, "paid")
        self.assertEqual(restarted.quote(*self.request[:3]).status, "refused")
        self.assertEqual(restarted.recover(), [])
        self.assertEqual(self.ledger(), [(240000,)])

    def test_lookup_unavailable_after_lost_receipt(self):
        payments = Payments(self.directory, ["after"])
        with patch.object(
            payments.provider, "lookup", side_effect=[None, TimeoutError]
        ):
            result = payments.confirm(*self.request)
        self.assertEqual(result.status, "review")
        self.assertEqual(payments.recover()[0].status, "paid")
        self.assertEqual(self.ledger(), [(240000,)])

    def test_mismatched_receipt_never_confirms(self):
        provider = self.payments.provider
        provider.issue("tamarind/TH-1001/THROW-LIN", "TH-1001", "THROW-LIN", 100)
        result = self.payments.confirm(*self.request)
        self.assertEqual(result.status, "review")
        self.assertEqual(self.ledger(), [(100,)])

    def test_racing_confirmations_share_receipt(self):
        with ThreadPoolExecutor(6) as pool:
            results = list(
                pool.map(lambda _: self.payments.confirm(*self.request), range(12))
            )
        self.assertEqual(len(set(results)), 1)
        self.assertEqual(results[0].status, "paid")
        self.assertEqual(self.ledger(), [(240000,)])

    def test_racing_lines_do_not_double_pay_shipping(self):
        first = self.order.items[0]
        second = replace(first, sku="OTHER")
        order = replace(self.order, items=(first, second))

        def confirm(sku):
            return self.payments.confirm(order, sku, "damaged", 249900)

        with ThreadPoolExecutor(2) as pool:
            outcomes = list(pool.map(confirm, (first.sku, second.sku)))
        self.assertEqual(sum(r.status == "paid" for r in outcomes), 1)
        self.assertEqual(self.ledger(), [(249900,)])
        remaining = order.items[
            next(i for i, r in enumerate(outcomes) if r.status != "paid")
        ]
        quote = self.payments.quote(order, remaining.sku, "damaged")
        self.assertEqual((quote.amount, quote.shipping), (240000, 0))
