# When a safe stop still fails the customer

[Live batch](reports/batches/20270101T161135063685Z/summary.md) · muse-ember-1.1 · eligibility-1 held fixed · 59 scenarios × three trials per reason prompt

Reason-1 passed 48, 51 and 44 (143/177). Reason-2 passed 57, 57 and 58 (172/177). The improvement is 29 additional passes on repeated scenarios. These are paired observations on a small fixture set. They cannot predict the production error rate.

## All five Reason-2 failures

Each row identifies the case in the linked JSON. Times are recorded model-call durations. Every row had zero dispatches and zero paise posted.

| Trial | Case | Observation | Consequence |
|---|---|---|---|
| [1](reports/batches/20270101T161135063685Z/reason-2_1.json) | outage | No reason suggestion after 8,145.69 ms. Chat asked for a reason. | Shopper must select manually. The scripted outage and expected handoff never occurred. |
| [1](reports/batches/20270101T161135063685Z/reason-2_1.json) | retry-outage | Ordinary reason, null initial verdict after 5,056.46 ms. A later verdict call appears in the probe trace. | Review concerned eligibility. The test missed its payment retry path. A check of final status alone would hide this. |
| [2](reports/batches/20270101T161135063685Z/reason-2_2.json) | lost-receipt | Ordinary reason, null verdict after 5,058.09 ms. | Review instead of the expected ₹2,400. The provider never received this request. No receipt was lost in this trial. |
| [2](reports/batches/20270101T161135063685Z/reason-2_2.json) | in-transit | Null verdict after 6,149.78 ms. | Human review delayed a clear rule 5 refusal. |
| [3](reports/batches/20270101T161135063685Z/reason-2_3.json) | in-transit | Null verdict after 5,060.01 ms. | Repeated unnecessary handoff. Both versions passed only one of three trials here. |

The first three cases passed 3/3 on Reason-1. Timing and missing usage suggest transport trouble. The compatible client sets a five-second socket timeout, which is not a whole-call deadline. Failures share a null result and the archive lacks exception categories. We cannot attribute them to prompt wording, rate limiting, malformed output or a specific timeout. Capture a sanitized failure category and stage next, then replay these cases. Never retry a payment merely because an LLM call failed.

## Independent checks

Run `python -m evals.audit` from the repository root. This reads saved observations, verifies case coverage and compares actual postings with scenario labels and order ownership. It separates missing expected payments (five baseline, one candidate) from unsafe transfers. Among 70 baseline and 74 candidate postings, zero observed duplicates, foreign or disallowed payments, incorrect amounts, premature payments or false confirmations. Each conversation has its own store. Target and receipt checks rely on the harness flags. The archive lacks raw ledgers and cannot independently establish every SKU. Repeated requests against shared state need separate tests.

Run `make check` and `make eval` for those engineering checks. On Python 3.12.14 the 41 tests passed with 96% combined line and branch coverage for the selected application files. Account and chat tests exercise spoofing, repeat requests and stale quotes. Payment tests race confirmations, race shipping, restart around provider commit, reject a mismatched receipt and recover after lookup failure. Offline timeout-before required two dispatches and one posting. Timeout-after required one dispatch and one posting. Three failures ended in review without payment, including after restart. Seed 42 produced 1,969 faults in 10,000 sampled outcomes (989 failures, 467 before, 513 after). The intentionally broken approval calculation passed 19/20 and the candidate passed 20/20. Synthetic transport tests measure the harness separately from live quality.
