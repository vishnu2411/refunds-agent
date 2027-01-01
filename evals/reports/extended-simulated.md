# Refund regression report

Synthetic transport — no live calls

59 cases × 3 runs per version. A case is stable when its decisions, payment results, follow-up states and failed checks agree across repeats.

## reason-1

- Passed per run: [58, 58, 58] out of 59. Variable cases: none.
- HTTP turn p50 / p95: 9.91 / 34.93 ms.

## reason-2

- Passed per run: [59, 59, 59] out of 59. Variable cases: none.
- HTTP turn p50 / p95: 10.15 / 35.93 ms.

## Changes and failures

| Scenario | Baseline passes | Candidate passes | Change | Failed checks (baseline → candidate) |
|---|---:|---:|---|---|
| negation | 0/3 | 3/3 | improved | final_status_exact, policy_verdict, rule_matches, suggestion_exact → — |

See summary.json for per-run outcomes and checks. Missing usage or rates mean cost is unavailable. Synthetic runs test the harness only.
