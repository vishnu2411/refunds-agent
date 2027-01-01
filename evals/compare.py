"""Compare both prompts on the same model, keeping every raw run."""

import argparse
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

from pydantic_evals import Case, Dataset

from refunds import intent

from .cases import CASES
from .run_eval import REPORT, TamarindInvariants, exercise, simulate
from .summary import read_rates, summarize

VERSIONS = ("reason-1", "reason-2")


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--simulate", action="store_true")
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument(
        "--summarize",
        type=Path,
        help="Regenerate the summary from a completed batch without API calls",
    )
    args = parser.parse_args()
    if args.summarize:
        return summarize(args.summarize)
    if args.runs < 1:
        parser.error("--runs must be positive")
    if args.simulate:
        os.environ.update(
            LLM_API_KEY="synthetic",
            LLM_MODEL="simulated",
            LLM_BASE_URL="https://example.invalid/v1",
        )
    if not args.simulate:
        read_rates()  # Validate before spending tokens.
    model = intent.active_model()
    if model == "offline":
        parser.error("Set LLM_API_KEY or GEMINI_API_KEY, or use --simulate")
    dataset = Dataset(
        name="Extended refund suite",
        cases=[Case(name=k, inputs=k) for k in CASES],
        evaluators=[TamarindInvariants()],
    )
    directory = (
        Path(__file__).parent
        / "reports"
        / "batches"
        / datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
    )
    directory.mkdir(parents=True)
    print(
        f"{model} | {len(CASES) * args.runs * 2} conversations | {directory}",
        flush=True,
    )
    for i in range(args.runs):
        for version in VERSIONS if i % 2 == 0 else VERSIONS[::-1]:
            os.environ["LLM_PROMPT_VERSION"] = version
            title = f"{version}_{i + 1}"
            report = dataset.evaluate_sync(
                simulate if args.simulate else exercise,
                name=title,
                progress=False,
                max_concurrency=1,
                metadata={
                    "model": model,
                    "prompt": version,
                    "simulated": args.simulate,
                    "runs": args.runs,
                },
            )
            (directory / f"{title}.json").write_bytes(
                REPORT.dump_json(report, indent=2)
            )
            print(f"Saved {title}", flush=True)

    return summarize(directory)


if __name__ == "__main__":
    raise SystemExit(main())
