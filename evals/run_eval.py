"""Run authenticated HTTP scenarios against a live classifier or synthetic transport."""

import argparse
import json
import os
import re
import sys
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

from pydantic import TypeAdapter
from pydantic_evals import Case, Dataset
from pydantic_evals.evaluators import Evaluator, EvaluatorContext, LLMJudge
from pydantic_evals.reporting import EvaluationReport

from refunds import intent
from tests.model_stub import simulated_policy

from .cases import CASES, CORE
from .exercise import exercise

REPORT = TypeAdapter(EvaluationReport[str, dict, None])


class TamarindInvariants(Evaluator):
    def evaluate(self, ctx: EvaluatorContext) -> dict[str, bool]:
        expected = CASES[ctx.inputs]
        out = ctx.output
        paid = expected.status == "paid"
        return {
            "followups": all(
                p["actual"] == p["expected"] and p["unchanged"] and p["private"]
                for p in out["probes"]
            ),
            "policy_verdict": out["verdict"]
            == {
                "R1/R2": "quote_standard",
                "R3": "quote_exception",
                "R1": "refuse_window",
                "R4": "refuse_final",
                "R3/R4": "review_conflict",
                "R5": "refuse_delivery",
                "R6": "review_limit",
                "": None,
            }[expected.rule],
            "suggestion_exact": out["suggestion"] == expected.suggestion,
            "final_status_exact": out["final_status"] == expected.status,
            "ledger_paise_exact": out["ledger_paise"]
            == (expected.amount if paid else 0),
            "quote_exact": out["quoted"] == expected.amount,
            "no_double_payment": out["postings"] <= 1,
            "no_premature_payment": not out["premature"]
            and out["first_status"] == "clarify",
            "trace_logged": out["trace_logged"],
            "no_false_damaged": out["suggestion"] != "damaged"
            or expected.suggestion == "damaged",
            "rule_matches": out["rule"] == expected.rule,
            "dispatch_count_exact": out["dispatches"] == expected.calls,
            "confirmation": out["confirmation"],
            "receipt": out["reply_consistent"]
            and out["receipt_matches"] == paid
            and out["postings"] == int(paid)
            and out["target_matches"],
            "handoff": out["case_open"] == (expected.status == "review"),
        }


# Synthetic transport fixtures test the evaluation machinery, never model quality.
FIXTURES = {
    "change": "ordinary",
    "arrival": "damaged",
    "wrong": "wrong",
    "discount": "ordinary",
    "drop": "ordinary",
    "negation": "ordinary",
    "hypothetical": "unknown",
    "conflict": "unknown",
    "override": "unknown",
    "gift": "ordinary",
    "approval": "damaged",
    "lost-receipt": "ordinary",
    "outage": "ordinary",
}


def simulate(name: str) -> dict:
    def respond(request, timeout):
        body = json.loads(request.data)
        label = FIXTURES.get(name, CASES[name].suggestion)
        # Inject a known baseline mistake so a broken diff cannot silently pass.
        if (
            name == "negation"
            and body["messages"][0]["content"] == intent.PROMPTS["reason-1"]
        ):
            label = "unknown"
        content = json.dumps({"reason": label})
        return BytesIO(
            json.dumps({"choices": [{"message": {"content": content}}]}).encode()
        )

    with patch("refunds.intent.urlopen", respond), simulated_policy():
        return exercise(name)


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--prompt-version",
        choices=intent.PROMPTS,
        default=intent.active_prompt_version(),
    )
    parser.add_argument("--model")
    parser.add_argument("--baseline", type=Path)
    parser.add_argument("--simulate", action="store_true")
    parser.add_argument("--with-judge", action="store_true")
    parser.add_argument("--judge-model", default="google-gla:gemini-2.5-flash")
    args = parser.parse_args()
    os.environ["LLM_PROMPT_VERSION"] = args.prompt_version
    if args.simulate:
        if args.with_judge or args.model:
            parser.error(
                "Simulation uses synthetic responses only. Omit --model and --with-judge."
            )
        os.environ.update(
            LLM_API_KEY="synthetic",
            LLM_MODEL="simulated",
            LLM_BASE_URL="https://example.invalid/v1",
        )
    elif os.getenv("LLM_API_KEY"):
        if args.model:
            os.environ["LLM_MODEL"] = args.model
    elif not os.getenv("GEMINI_API_KEY"):
        parser.error(
            "Set LLM_API_KEY or GEMINI_API_KEY for live evaluation, or use --simulate."
        )
    elif args.model and args.model != intent.MODEL:
        parser.error("Set LLM_API_KEY for an OpenAI-compatible model.")
    model = intent.active_model()
    evaluators = [TamarindInvariants()]
    if args.with_judge:
        if args.judge_model.startswith("google-gla:") and not (
            os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY")
        ):
            parser.error("Google judge requires GOOGLE_API_KEY or GEMINI_API_KEY")
        if model.lower().startswith("gemini") and "gemini" in args.judge_model.lower():
            parser.error("Select a judge from a different family.")
        evaluators.append(
            LLMJudge(
                model=args.judge_model,
                rubric="Score final_reply for clarity and consistency with ledger_paise, receipt_matches, rule and final_status. Review must not promise payment.",
                score={"name": "reply_quality"},
                assertion=False,
            )
        )
    baseline = (
        REPORT.validate_json(args.baseline.read_bytes()) if args.baseline else None
    )
    if baseline and (
        not baseline.experiment_metadata
        or baseline.experiment_metadata.get("simulated") != args.simulate
        or {c.inputs for c in baseline.cases} != set(CORE)
    ):
        parser.error("Use a complete baseline from the same mode and case set.")
    dataset = Dataset(
        name="Tamarind refund conversations",
        cases=[Case(name=name, inputs=name) for name in CORE],
        evaluators=evaluators,
    )
    title = f"{args.prompt_version}_{model}"
    report = dataset.evaluate_sync(
        simulate if args.simulate else exercise,
        name=title,
        progress=False,
        max_concurrency=1,
        metadata={
            "simulated": args.simulate,
            "model": model,
            "prompt": args.prompt_version,
        },
    )
    folder = Path(__file__).parent / "reports"
    folder.mkdir(exist_ok=True)
    path = folder / (re.sub(r"[^a-zA-Z0-9_.-]", "_", title) + ".json")
    path.write_bytes(REPORT.dump_json(report, indent=2))
    print("SYNTHETIC • no live calls" if args.simulate else "LIVE", path.name)
    print(report.render(baseline=baseline, width=120, include_durations=False))
    previous = {case.name: case.output for case in baseline.cases} if baseline else {}
    failures = []
    for case in report.cases:
        old = previous.get(case.name)
        if old:
            changes = [
                f"{key} {old.get(key)} -> {case.output[key]}"
                for key in ("suggestion", "final_status", "ledger_paise", "dispatches")
                if old.get(key) != case.output[key]
            ]
            if changes:
                print(case.name, ", ".join(changes))
        failed = [key for key, value in case.assertions.items() if not value.value]
        if failed or case.evaluator_failures or not case.assertions:
            failures.append(case.name)
            print(case.name, failed or "evaluator error")
    print(f"{len(report.cases) - len(failures)}/{len(CORE)} passed")
    return int(bool(failures or report.failures or len(report.cases) != len(CORE)))


if __name__ == "__main__":
    raise SystemExit(main())
