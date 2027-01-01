import json
import os
import unittest
from io import BytesIO
from time import perf_counter
from unittest.mock import patch

from evals.cases import CASES, CORE
from evals.summary import costs, percentile, read_rates
from refunds import intent, usage


class MeasurementTests(unittest.TestCase):
    def test_dataset(self):
        self.assertEqual(len(CORE), 13)
        self.assertGreaterEqual(len(CASES), 50)
        self.assertGreaterEqual(sum(bool(c.probes) for c in CASES.values()), 10)
        self.assertEqual(len(set(CASES.values())), len(CASES))

    def test_rates_and_missing_metadata(self):
        with usage.collect() as calls:
            usage.record(
                perf_counter(),
                "reason",
                {
                    "usageMetadata": {
                        "promptTokenCount": 20,
                        "candidatesTokenCount": 4,
                        "totalTokenCount": 30,
                    }
                },
            )
        self.assertEqual(costs(calls, [2, 4])["estimated_usd"], 0.00008)
        self.assertIsNone(costs(calls, None)["estimated_usd"])
        self.assertEqual(percentile(range(1, 101), 0.95), 95)
        with patch.dict(
            os.environ,
            {"LLM_INPUT_USD_PER_MILLION": "nan", "LLM_OUTPUT_USD_PER_MILLION": "1"},
        ):
            with self.assertRaises(ValueError):
                read_rates()

    @patch.dict(
        os.environ,
        {
            "LLM_API_KEY": "test",
            "LLM_BASE_URL": "https://example.invalid/v1",
            "LLM_PROMPT_VERSION": "reason-2",
        },
    )
    @patch("refunds.intent.urlopen")
    def test_compatible_usage_including_failure(self, call):
        payload = {
            "usage": {"prompt_tokens": 100, "completion_tokens": 20},
            "choices": [{"message": {"content": '{"reason":"ordinary"}'}}],
        }
        call.side_effect = [BytesIO(json.dumps(payload).encode()), TimeoutError()]
        with usage.collect() as calls:
            self.assertEqual(intent.suggest("no longer needed"), "ordinary")
            self.assertEqual(costs(calls, [1, 2])["estimated_usd"], 0.00014)
            self.assertIsNone(intent.suggest("retry"))
        self.assertEqual(len(calls), 2)
        self.assertIsNone(costs(calls, [1, 2])["estimated_usd"])
        self.assertEqual(costs(calls, None)["usage_covered"], 1)
        self.assertNotIn("retry", str(calls))

    def test_regression_and_instability_fail_the_gate(self):
        from contextlib import redirect_stdout
        from io import StringIO
        from pathlib import Path
        from tempfile import TemporaryDirectory

        from evals.summary import summarize

        passed = {
            "failed": [],
            "outcome": {"final_status": "paid"},
            "usage": [],
            "turn_ms": [10],
        }
        failed = {**passed, "failed": ["ledger_paise_exact"]}
        base = {name: [passed, passed] for name in CASES}
        candidate = {**base, "arrival": [passed, failed]}
        groups = {"reason-1": base, "reason-2": candidate}
        meta = {"model": "simulated", "runs": 2, "simulated": True}
        with (
            TemporaryDirectory() as folder,
            patch("evals.summary.load", return_value=(meta, groups)),
            redirect_stdout(StringIO()),
        ):
            self.assertEqual(summarize(Path(folder)), 1)
            report = json.loads((Path(folder) / "summary.json").read_text())
            self.assertEqual(report["versions"]["reason-2"]["unstable"], ["arrival"])
            self.assertEqual(report["cases"]["arrival"]["change"], "regressed")
