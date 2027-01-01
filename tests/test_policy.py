"""Independent examples derived from the seven written rules and fixture facts."""

import json
import unittest
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

from refunds.policy import SEED, decide, load_orders
from tests.model_stub import simulated_policy


class PolicyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.enterClassContext(simulated_policy())
        cls.orders = load_orders()

    def test_owned_lines(self):
        cases = [
            (1001, 0, "ordinary", "quote", 240000, 0),
            (1001, 0, "damaged", "quote", 249900, 9900),
            (1002, 0, "ordinary", "quote", 185000, 0),
            (1003, 0, "ordinary", "refused", 0, 0),
            (1003, 0, "wrong", "quote", 334900, 14900),
            (1004, 0, "ordinary", "refused", 0, 0),
            (1004, 0, "damaged", "review", 0, 0),
            (1005, 0, "ordinary", "review", 1200000, 0),
            (1006, 0, "wrong", "refused", 0, 0),
            (1007, 0, "wrong", "refused", 0, 0),
            (1008, 0, "ordinary", "refused", 0, 0),
            (1009, 0, "damaged", "quote", 434900, 14900),
            (1009, 1, "ordinary", "refused", 0, 0),
            (1010, 0, "ordinary", "refused", 0, 0),
            (1010, 0, "damaged", "quote", 159900, 14900),
            (1011, 0, "ordinary", "quote", 476000, 0),
            (1012, 0, "ordinary", "quote", 499950, 0),
            (1012, 0, "wrong", "review", 511950, 12000),
        ]
        self.assertEqual(len(self.orders), 12)
        for number, index, reason, status, amount, shipping in cases:
            order = self.orders[f"TH-{number}"]
            with self.subTest(number=number, index=index, reason=reason):
                result = decide(order, order.items[index].sku, reason)
                self.assertEqual(
                    (result.status, result.amount, result.shipping),
                    (status, amount, shipping),
                )
                self.assertTrue(result.rule and result.explanation)

    def test_cancellation_only_before_shipping(self):
        for number, offer in [(1007, False), (1008, True)]:
            order = self.orders[f"TH-{number}"]
            decision = decide(order, order.items[0].sku, "ordinary")
            self.assertEqual("cancel" in decision.explanation, offer)

    def test_inclusive_windows_and_missing_dates(self):
        for reason, last in [("ordinary", 30), ("wrong", 90), ("damaged", 90)]:
            for days, status in [
                (-1, "review"),
                (None, "review"),
                (0, "quote"),
                (last - 1, "quote"),
                (last, "quote"),
                (last + 1, "refused"),
            ]:
                order = replace(self.orders["TH-1001"], days=days)
                with self.subTest(days=days, reason=reason):
                    self.assertEqual(decide(order, "THROW-LIN", reason).status, status)

    def test_cumulative_paise_threshold(self):
        order = self.orders["TH-1001"]
        for prior, status in [(250099, "quote"), (250100, "quote"), (250101, "review")]:
            self.assertEqual(
                decide(order, "THROW-LIN", "damaged", prior).status, status
            )
        self.assertEqual(decide(order, "THROW-LIN", "wrong", 10000, True).shipping, 0)
        with self.assertRaises(ValueError):
            decide(order, "THROW-LIN", "ordinary", -1)

    def test_historical_shipping(self):
        order = self.orders["TH-1009"]
        for previous, status, shipping in [
            (110000, "review", 14900),
            (124900, "review", 0),
            (123456, "review", 0),
        ]:
            seeded = replace(order, refunds=(("VASE-CLR", previous),))
            result = decide(seeded, "DINE-SET", "wrong")
            self.assertEqual((result.status, result.shipping), (status, shipping))

    def test_no_zero_value_payments(self):
        order = self.orders["TH-1001"]
        free = replace(order, items=(replace(order.items[0], paid=0),))
        self.assertEqual(decide(free, "THROW-LIN", "ordinary").status, "review")

    def test_unknown_input_cannot_quote(self):
        order = self.orders["TH-1001"]
        self.assertEqual(decide(order, "bad", "ordinary").status, "review")
        self.assertEqual(decide(order, "THROW-LIN", "override").status, "review")

    def test_invalid_fixtures(self):
        raw = SEED.read_text()
        data = json.loads(raw)
        order = data["orders"][0]
        order["items"].append(order["items"][0])
        with TemporaryDirectory() as folder:
            path = Path(folder) / "data.json"
            for invalid in [
                json.dumps(data),
                raw.replace("4999.50", "4999.501"),
                raw.replace('"CU-1"', '"CU-9"', 1),
                raw.replace("TH-1001", "TH-1002"),
                raw.replace('"INR"', '"USD"'),
                raw.replace('"shipped"', '"unknown"'),
                raw.replace('"paid": 2400', '"paid": -1'),
                raw.replace("CUSH-SET", "", 1),
                raw.replace('"delivered_days_ago": 6', '"delivered_days_ago": true'),
                raw.replace('"CUSH-SET"', '"OTHER"', 1),
            ]:
                path.write_text(invalid)
                with self.assertRaises(ValueError):
                    load_orders(path)
