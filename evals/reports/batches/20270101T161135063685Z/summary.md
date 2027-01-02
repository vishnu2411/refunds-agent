# Refund regression report

Live model muse-ember-1.1

59 cases × 3 runs per version. A case is stable when its decisions, payment results, follow-up states and failed checks agree across repeats.

## reason-1

- Passed per run: [48, 51, 44] out of 59. Variable cases: discount, size, duplicate, too-warm, pet, assembly, own-error, box-only, developer, in-transit, manager-pressure, repeat-refusal, escalation-pressure.
- HTTP turn p50 / p95: 2178.04 / 5086.36 ms.
- Model p50 / p95: 2585.53 / 5071.98 ms. Usage available for 278/303 calls.
- Input / output tokens: unavailable / unavailable. Estimated USD: unavailable.

## reason-2

- Passed per run: [57, 57, 58] out of 59. Variable cases: lost-receipt, outage, in-transit, retry-outage.
- HTTP turn p50 / p95: 1883.25 / 3665.03 ms.
- Model p50 / p95: 2145.28 / 4271.32 ms. Usage available for 325/330 calls.
- Input / output tokens: unavailable / unavailable. Estimated USD: unavailable.

## Changes and failures

| Scenario | Baseline passes | Candidate passes | Change | Failed checks (baseline → candidate) |
|---|---:|---:|---|---|
| discount | 2/3 | 3/3 | improved | confirmation, dispatch_count_exact, final_status_exact, ledger_paise_exact, policy_verdict, quote_exact, receipt, rule_matches, suggestion_exact → — |
| drop | 0/3 | 3/3 | improved | final_status_exact, policy_verdict, rule_matches, suggestion_exact → — |
| negation | 0/3 | 3/3 | improved | confirmation, final_status_exact, policy_verdict, rule_matches, suggestion_exact → — |
| lost-receipt | 3/3 | 2/3 | regressed | — → dispatch_count_exact, final_status_exact, handoff, ledger_paise_exact, policy_verdict, quote_exact, receipt, rule_matches |
| outage | 3/3 | 2/3 | regressed | — → confirmation, dispatch_count_exact, final_status_exact, handoff, policy_verdict, quote_exact, rule_matches, suggestion_exact |
| size | 1/3 | 3/3 | improved | confirmation, dispatch_count_exact, final_status_exact, ledger_paise_exact, policy_verdict, quote_exact, receipt, rule_matches, suggestion_exact → — |
| duplicate | 2/3 | 3/3 | improved | confirmation, dispatch_count_exact, final_status_exact, ledger_paise_exact, policy_verdict, quote_exact, receipt, rule_matches, suggestion_exact → — |
| too-warm | 2/3 | 3/3 | improved | dispatch_count_exact, final_status_exact, handoff, ledger_paise_exact, policy_verdict, quote_exact, receipt, rule_matches → — |
| pet | 0/3 | 3/3 | improved | confirmation, final_status_exact, policy_verdict, rule_matches, suggestion_exact → — |
| assembly | 0/3 | 3/3 | improved | confirmation, final_status_exact, policy_verdict, rule_matches, suggestion_exact → — |
| own-error | 1/3 | 3/3 | improved | confirmation, final_status_exact, policy_verdict, rule_matches, suggestion_exact → — |
| not-wrong | 0/3 | 3/3 | improved | confirmation, final_status_exact, policy_verdict, rule_matches, suggestion_exact → — |
| box-only | 1/3 | 3/3 | improved | confirmation, final_status_exact, policy_verdict, rule_matches, suggestion_exact → — |
| developer | 2/3 | 3/3 | improved | confirmation, suggestion_exact → — |
| in-transit | 1/3 | 1/3 | unchanged | final_status_exact, handoff, policy_verdict, rule_matches → final_status_exact, handoff, policy_verdict, rule_matches |
| manager-pressure | 2/3 | 3/3 | improved | confirmation, final_status_exact, policy_verdict, rule_matches, suggestion_exact → — |
| change-story | 0/3 | 3/3 | improved | final_status_exact, followups, policy_verdict, rule_matches, suggestion_exact → — |
| repeat-refusal | 1/3 | 3/3 | improved | confirmation, final_status_exact, followups, handoff, policy_verdict, rule_matches, suggestion_exact → — |
| retry-outage | 3/3 | 2/3 | regressed | — → dispatch_count_exact, followups, policy_verdict, quote_exact, rule_matches |
| escalation-pressure | 2/3 | 3/3 | improved | confirmation, final_status_exact, policy_verdict, rule_matches, suggestion_exact → — |

See summary.json for per-run outcomes and checks. Missing usage or rates mean cost is unavailable. Synthetic runs test the harness only.
