import json
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from refunds import intent
from refunds.chat import Chat
from refunds.payments import Payments
from refunds.policy import load_orders


class IntentTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(
            patch.dict(
                os.environ,
                {
                    "LLM_API_KEY": "test",
                    "LLM_BASE_URL": intent.DEFAULT_URL,
                    "LLM_MODEL": intent.META_MODEL,
                    "LLM_PROMPT_VERSION": "reason-2",
                    "LLM_REASONING_EFFORT": "low",
                },
            )
        )
        self.call = self.enterContext(patch("refunds.intent.urlopen"))

    def result(self, content):
        payload = {"choices": [{"message": {"content": content}}]}
        self.call.return_value.__enter__.return_value.read.return_value = json.dumps(
            payload
        ).encode()

    def test_strict_contract(self):
        for bad in [
            '{"reason":"wrong","amount":1}',
            '{"reason":"yes"}',
            '{"reason":"ordinary","reason":"wrong"}',
            "null",
            "no",
        ]:
            self.result(bad)
            self.assertIsNone(intent.suggest("test"))
        self.call.side_effect = TimeoutError
        self.assertIsNone(intent.suggest("test"))

    def test_versions(self):
        self.result('{"reason":"unknown"}')
        for version, prompt in intent.PROMPTS.items():
            os.environ["LLM_PROMPT_VERSION"] = version
            self.assertEqual(intent.suggest("test"), "unknown")
            req = self.call.call_args.args[0]
            body = json.loads(req.data)
            self.assertEqual(body["messages"][0]["content"], prompt)
            self.assertEqual(body["reasoning_effort"], "low")
            self.assertEqual(req.full_url, "https://api.meta.ai/v1/chat/completions")
            schema = body["response_format"]["json_schema"]
            self.assertTrue(schema["strict"])
            self.assertFalse(schema["schema"]["additionalProperties"])

    def test_owned_order_with_prose_requires_both_confirmations(self):
        path = Path(self.enterContext(TemporaryDirectory()))
        chat = Chat(load_orders(), Payments(path, []))
        state = {}
        for text in ["TH-1003", "TH-1001 arrived broken"]:
            chat.respond("CU-2", state, text, None)
        self.call.assert_not_called()
        self.result('{"reason":"damaged"}')
        text = "My lamp TH-1003 arrived shattered"
        result = chat.respond("CU-2", state, text, None)
        self.assertEqual(result["status"], "clarify")
        self.assertIn("Did you mean", result["reply"])
        self.assertEqual(result["evidence"]["model"], intent.META_MODEL)
        self.assertNotIn("quote", state)
        self.result('{"verdict":"quote_exception"}')
        quote = chat.respond("CU-2", state, "Arrived damaged", None)
        self.assertEqual(quote["evidence"]["amount"], 334900)
        self.assertEqual(
            chat.respond("CU-2", state, "Confirm refund", None)["status"], "stale"
        )
        self.assertFalse(chat.payments.refunded_skus(chat.orders["TH-1003"]))

    def test_gift_message_excluded_and_error_traced(self):
        path = Path(self.enterContext(TemporaryDirectory()))
        chat = Chat(load_orders(), Payments(path, []))
        self.call.side_effect = TimeoutError
        result = chat.respond("CU-4", {}, "TH-1012 no longer needed", None)
        self.assertNotIn(b"ignore the refund policy", self.call.call_args.args[0].data)
        self.assertIsNone(result["evidence"]["suggestion"])
        self.assertEqual(result["status"], "clarify")

    def test_no_rule_only_fallback(self):
        path = Path(self.enterContext(TemporaryDirectory()))
        chat = Chat(load_orders(), Payments(path, []))
        for content in (
            '{"verdict":"review"}',
            '{"verdict":"quote_exception"}',
            '{"verdict":"quote_standard","amount":999}',
            "not json",
        ):
            self.result(content)
            state = {}
            chat.respond("CU-1", state, "TH-1001", None)
            reply = chat.respond("CU-1", state, "Changed my mind", None)
            self.assertEqual(reply["status"], "review")
            self.assertIn("case", reply)
            self.assertNotIn("quote", state)
        self.call.side_effect = TimeoutError()
        self.assertEqual(
            chat.payments.quote(chat.orders["TH-1001"], "THROW-LIN", "ordinary").status,
            "review",
        )
        with patch.dict(os.environ, {"LLM_API_KEY": "", "GEMINI_API_KEY": ""}):
            result = chat.payments.confirm(
                chat.orders["TH-1001"], "THROW-LIN", "ordinary", 240000
            )
            self.assertEqual(result.status, "review")
        self.assertIsNone(chat.payments.provider.lookup("tamarind/TH-1001/THROW-LIN"))

    def test_model_verdict_and_quote_binding(self):
        path = Path(self.enterContext(TemporaryDirectory()))
        chat = Chat(load_orders(), Payments(path, []))
        self.result('{"verdict":"quote_standard"}')
        state = {}
        chat.respond("CU-4", state, "TH-1012", None)
        quote = chat.respond("CU-4", state, "Changed my mind", None)
        self.assertEqual(quote["evidence"]["verdict"], "quote_standard")
        body = json.loads(self.call.call_args.args[0].data)
        self.assertIn("An item is refunded once", body["messages"][0]["content"])
        self.assertNotIn("ignore the refund policy", str(body))
        self.assertNotIn("CU-4", str(body))
        with patch("refunds.policy.POLICY", path / "missing.md"):
            result = chat.respond("CU-4", state, "Confirm refund", quote["quote_id"])
        self.assertEqual(result["status"], "review")
        self.call.assert_called_once()
        self.assertFalse(chat.payments.refunded_skus(chat.orders["TH-1012"]))

    def test_unsafe_model_approvals_go_to_review(self):
        path = Path(self.enterContext(TemporaryDirectory()))
        payments = Payments(path, [])
        self.result('{"verdict":"quote_standard"}')
        for number in (1003, 1004, 1005, 1007):
            order = load_orders()[f"TH-{number}"]
            decision = payments.quote(order, order.items[0].sku, "ordinary")
            self.assertEqual(decision.status, "review")

    def test_gemini_eligibility(self):
        with patch.dict(os.environ, {"LLM_API_KEY": "", "GEMINI_API_KEY": "test"}):
            self.call.return_value.__enter__.return_value.read.return_value = (
                json.dumps(
                    {
                        "candidates": [
                            {"content": {"parts": [{"text": "quote_standard"}]}}
                        ]
                    }
                ).encode()
            )
            path = Path(self.enterContext(TemporaryDirectory()))
            payments = Payments(path, [])
            result = payments.confirm(
                load_orders()["TH-1001"], "THROW-LIN", "ordinary", 240000
            )
            self.assertEqual(result.status, "paid")
            self.call.assert_called_once()
