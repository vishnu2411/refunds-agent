"""Drive the same HTTP and transaction boundaries as the browser."""

import json
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from app import create_app
from evaluate import rows
from refunds import intent, usage
from refunds.chat import REASONS
from tests.accounts import csrf, login

from .cases import CASES


def exercise(name: str) -> dict:
    scenario = CASES[name]
    with TemporaryDirectory() as tmp, usage.collect() as usage_log:
        folder = Path(tmp)
        client = create_app(folder, list(scenario.faults)).test_client()
        login(client, scenario.owner)
        headers = {"X-CSRF-Token": csrf(client)}
        responses = []
        latencies = []

        def send(text, **extra):
            body = {"text": text, "turn_id": str(len(responses)), **extra}
            start = perf_counter()
            response = client.post("/chat", json=body, headers=headers)
            latencies.append(round((perf_counter() - start) * 1000, 2))
            if response.status_code != 200:
                raise RuntimeError(f"Chat returned HTTP {response.status_code}")
            responses.append(response.json)
            return response.json

        def ledger():
            return rows(
                folder, "provider", "SELECT order_id,sku,amount,receipt FROM ledger"
            )

        def calls():
            return len(
                rows(folder, "claims", "SELECT key FROM events WHERE event='dispatch'")
            )

        first = send(scenario.text)
        evidence = first["evidence"]
        suggestion = evidence.get("suggestion")
        labels = {v: k for k, v in REASONS.items()}
        premature = bool(ledger() or calls())
        decision = first
        # Follow the actual offered suggestion. The override case explicitly clarifies.
        reason = scenario.correction or suggestion
        if reason in labels and labels[reason] in first["choices"]:
            decision = send(labels[reason])
        premature |= bool(ledger() or calls())
        final = decision
        if decision["status"] == "quote":
            final = send("Confirm refund", quote_id=decision["quote_id"])
        postings = ledger()
        before = calls()
        probes = []
        for text, expected in scenario.probes:
            extra = (
                {"quote_id": decision.get("quote_id", "forged")}
                if text == "Confirm refund"
                else {}
            )
            reply = send(text, **extra)
            probes.append(
                {
                    "text": text,
                    "expected": expected,
                    "actual": reply["status"],
                    "unchanged": postings == ledger() and calls() == before,
                    "private": name != "foreign-switch"
                    or "order" not in reply["evidence"]
                    and "Lamp" not in reply["reply"],
                }
            )
        transcript = [
            json.loads(r[0])
            for r in rows(folder, "chat", "SELECT response FROM turns ORDER BY rowid")
        ]
        order = re.search(r"TH-\d+", scenario.text)[0]
        return {
            "probes": probes,
            "turn_ms": latencies,
            "usage": usage_log,
            "suggestion": suggestion,
            "model": evidence.get("model"),
            "prompt": evidence.get("prompt"),
            "first_status": first["status"],
            "confirmation": suggestion == "unknown"
            or (
                suggestion in labels
                and first["reply"].startswith("Did you mean")
                and first["choices"][0] == labels[suggestion]
            ),
            "final_status": final["status"],
            "final_reply": final["reply"],
            "verdict": decision["evidence"].get("verdict"),
            "policy_prompt": decision["evidence"].get("prompt")
            if decision is not first
            else None,
            "quoted": decision["evidence"].get("amount", 0),
            "rule": decision["evidence"].get("rule", ""),
            "case_open": bool(final.get("case")),
            "ledger_paise": sum(r[2] for r in postings),
            "postings": len(postings),
            "target_matches": all(
                r[0] == order and r[1] == evidence.get("sku") for r in postings
            ),
            "dispatches": calls(),
            "premature": premature,
            "receipt_matches": len(postings) == 1 and postings[0][3] in final["reply"],
            "reply_consistent": all(
                r["reply"].startswith("Refunded ") == (r["status"] == "paid")
                for r in responses
            ),
            "trace_logged": transcript == responses
            and all(r["evidence"]["owner"] == scenario.owner for r in transcript)
            and evidence.get("model") == intent.active_model()
            and evidence.get("prompt") == intent.active_prompt_version()
            and "suggestion" in evidence,
        }
