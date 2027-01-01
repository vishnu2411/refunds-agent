"""Summarize paired runs without averaging away individual payment failures."""

import json
import math
import os
from collections import Counter
from pathlib import Path

from .cases import CASES


def percentile(values, fraction):
    return sorted(values)[math.ceil(len(values) * fraction) - 1] if values else None


def costs(calls, rates):
    covered = [
        c
        for c in calls
        if c["input_tokens"] is not None and c["output_tokens"] is not None
    ]
    complete = bool(calls) and len(covered) == len(calls)
    inputs = sum(c["input_tokens"] for c in covered) if complete else None
    outputs = sum(c["output_tokens"] for c in covered) if complete else None
    estimate = None
    if complete and rates is not None:
        estimate = round((inputs * rates[0] + outputs * rates[1]) / 1_000_000, 8)
    return {
        "calls": len(calls),
        "usage_covered": len(covered),
        "input_tokens": inputs,
        "output_tokens": outputs,
        "estimated_usd": estimate,
    }


def read_rates():
    values = [os.getenv(f"LLM_{kind}_USD_PER_MILLION") for kind in ("INPUT", "OUTPUT")]
    if not all(values):
        return None
    rates = list(map(float, values))
    if any(not math.isfinite(rate) or rate < 0 for rate in rates):
        raise ValueError("Token rates must be finite and nonnegative")
    return rates


def load(directory):
    from .run_eval import REPORT

    first = REPORT.validate_json((directory / "reason-1_1.json").read_bytes())
    meta = first.experiment_metadata
    groups = {}
    for version in ("reason-1", "reason-2"):
        group = {name: [] for name in CASES}
        for i in range(1, meta["runs"] + 1):
            path = directory / f"{version}_{i}.json"
            report = REPORT.validate_json(path.read_bytes())
            if (
                report.experiment_metadata != {**meta, "prompt": version}
                or report.name != path.stem
            ):
                raise ValueError(f"Mismatched metadata in {path}")
            if (
                report.failures
                or len(report.cases) != len(CASES)
                or {case.inputs for case in report.cases} != set(CASES)
            ):
                raise ValueError(f"Missing, failed or duplicate cases in {path}")
            for case in report.cases:
                if case.evaluator_failures or not case.assertions:
                    raise ValueError(f"Incomplete scoring in {path}: {case.name}")
                failed = sorted(k for k, v in case.assertions.items() if not v.value)
                out = case.output
                outcome = {
                    k: out[k]
                    for k in (
                        "suggestion",
                        "verdict",
                        "rule",
                        "final_status",
                        "ledger_paise",
                        "dispatches",
                    )
                }
                outcome["followups"] = [p["actual"] for p in out["probes"]]
                group[case.inputs].append(
                    {
                        "failed": failed,
                        "outcome": outcome,
                        "usage": out["usage"],
                        "turn_ms": out["turn_ms"],
                    }
                )
        groups[version] = group
    return meta, groups


def summarize(directory: Path):
    meta, groups = load(directory)
    rates = None if meta["simulated"] else read_rates()
    runs = meta["runs"]
    title = (
        "Synthetic transport — no live calls"
        if meta["simulated"]
        else f"Live model {meta['model']}"
    )
    lines = [
        "# Refund regression report",
        "",
        title,
        "",
        f"{len(CASES)} cases × {runs} runs per version. A case is stable when its decisions, payment results, follow-up states and failed checks agree across repeats.",
        "",
    ]
    result = {
        "model": meta["model"],
        "simulated": meta["simulated"],
        "runs": runs,
        "usd_per_million": rates,
        "versions": {},
        "cases": {},
    }
    for version, group in groups.items():
        trials = [trial for series in group.values() for trial in series]
        turns = [ms for trial in trials for ms in trial["turn_ms"]]
        calls = [call for trial in trials for call in trial["usage"]]
        stats = costs(calls, rates)
        stats.update(
            passes=[
                sum(not series[i]["failed"] for series in group.values())
                for i in range(runs)
            ],
            unstable=[
                name
                for name, series in group.items()
                if len(
                    {
                        json.dumps([t["outcome"], t["failed"]], sort_keys=True)
                        for t in series
                    }
                )
                > 1
            ],
            failed_checks=dict(Counter(f for trial in trials for f in trial["failed"])),
        )
        for key, values in [
            ("turn", turns),
            ("model", [] if meta["simulated"] else [c["ms"] for c in calls]),
        ]:
            for pct in (50, 95):
                stats[f"{key}_p{pct}_ms"] = percentile(values, pct / 100)
        result["versions"][version] = stats
        lines += [
            f"## {version}",
            "",
            f"- Passed per run: {stats['passes']} out of {len(CASES)}. Variable cases: {', '.join(stats['unstable']) or ('none' if runs > 1 else 'unmeasured')}.",
            f"- HTTP turn p50 / p95: {stats['turn_p50_ms']} / {stats['turn_p95_ms']} ms.",
        ]
        if not meta["simulated"]:
            lines.extend(
                [
                    f"- Model p50 / p95: {stats['model_p50_ms']} / {stats['model_p95_ms']} ms. Usage available for {stats['usage_covered']}/{stats['calls']} calls.",
                    f"- Input / output tokens: {stats['input_tokens']} / {stats['output_tokens']}. Estimated USD: {stats['estimated_usd']}.",
                ]
            )
        lines.append("")
    lines += [
        "## Changes and failures",
        "",
        "| Scenario | Baseline passes | Candidate passes | Change | Failed checks (baseline → candidate) |",
        "|---|---:|---:|---|---|",
    ]
    for name in CASES:
        a, b = [g[name] for g in groups.values()]
        before, after = [sum(not t["failed"] for t in series) for series in (a, b)]
        change = (
            "improved"
            if after > before
            else "regressed"
            if after < before
            else "unchanged"
        )
        result["cases"][name] = {"change": change, "baseline": a, "candidate": b}
        if min(before, after) < runs:
            left, right = [
                ", ".join(sorted({f for t in series for f in t["failed"]})) or "—"
                for series in (a, b)
            ]
            lines.append(
                f"| {name} | {before}/{runs} | {after}/{runs} | {change} | {left} → {right} |"
            )
    lines += [
        "",
        "See summary.json for per-run outcomes and checks. Missing usage or rates mean cost is unavailable. Synthetic runs test the harness only.",
        "",
    ]
    (directory / "summary.json").write_text(
        json.dumps(result, indent=2), encoding="utf-8"
    )
    markdown = "\n".join(lines).replace("None", "unavailable")
    (directory / "summary.md").write_text(markdown, encoding="utf-8")
    print(markdown)
    return int(bool(result["versions"]["reason-2"]["failed_checks"]))
