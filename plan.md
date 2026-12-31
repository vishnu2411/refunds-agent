# Tamarind Home refund agent plan

## Implementation Overview

Draft based on [research](research.md) and the [RPI Plan template](https://github.com/patrob/rpi-strategy/blob/main/docs/phases/Plan.md). The smallest useful demo takes one owned line from a question to a verifiable receipt. It also explains a refusal and creates a durable support case when resolution is unsafe. All commands and metrics below are proposed.

**Trust boundaries**

1. Serve a plain same-origin page with Flask. A local demo persona selector issues an opaque session cookie (HttpOnly, SameSite=Strict). Bind each conversation to the session and customer. Check origin and CSRF token on writes. Switching persona invalidates prior chats. This demonstrates authorization after login. Anyone with the demo can select a persona.
2. POST /chat accepts conversation ID, unique turn ID and text or a structured selection. Return state, reply, allowed choices and a trace reference. Persist the response per turn and reject changed payloads under the same ID. Scope every lookup by session owner before exposing order facts. Escape rendered text.
3. An optional Gemini adapter receives only the current synthetic utterance and allowed intent schema via generateContent over HTTPS. Read GEMINI_API_KEY from the environment. Accept only intent, order reference, item hint and reason enum. Reject extra fields. On invalid output or a three-second timeout, ask through guided choices. No tools, secrets, gift messages or ledger access in model context. Offline mode accepts literal order IDs and guided answers. A model suggestion cannot serve as confirmation.
4. Ask for missing facts, distinguish arrival damage from later breakage and show the exact selected line, reason and amount. A server-issued, single-use quote binds those fields to owner, expiry and policy version. Require an explicit confirmation action. Changes invalidate it. Refuse with rule and evidence, or save a person-review case with a reference. Stop after two unsuccessful clarifications and offer review. For mixed baskets explain each result and require selection of one eligible line at a time.
5. Load JSON with Decimal, reject fractional paise and store integer paise. A pure policy function takes owned facts, reason, prior claims and version. Check prior payment or pending claim, delivery, sale conflicts, age, shipping then approval per A1–A6. Return disposition, ordered rule IDs, amount breakdown and reason code. Server templates alone describe financial outcomes.

**Payment protocol**

Use two SQLite files to keep the provider independent. At confirmation, BEGIN IMMEDIATE, reload eligibility and check the quote. Serialize order-level totals and shipping. If another line has an unresolved reservation, defer this claim. Insert a unique claim on (order_id, sku), reserve shipping if due, consume the quote and append an event in one transaction. Seed historical payments before serving. Never hold a database lock over a provider call.

The fake provider exposes issue(key, order, sku, amount_paise) and lookup(key). Use a stable shop/order/line key across chats, versions and restarts. Enforce unique keys in the provider ledger, return the original receipt on replay and reject different parameters. Scriptable first-attempt outcomes use 80% success, 10% pre-write failure, 5% pre-write timeout and 5% post-commit timeout. Replay of a known key returns its receipt. Report observed rates separately for fresh calls and replays.

On a matching durable receipt, mark paid and append the receipt event atomically before saying “refunded”. After errors or a crash, look up the original key. Retry only the identical request, at most twice more across restarts, with a durable attempt counter. If lookup is unavailable, inconsistent or still unresolved, persist a review case and retain the reservation. Tell the customer status is unconfirmed. Startup and status checks reconcile unfinished claims, including review cases by lookup only. Never create a fresh key to escape uncertainty. A crash after a local commit must allow the same turn to recover its result.

**Evidence**

Append ordered events with conversation and turn IDs, actor, selected facts and source, validated slots, policy/model/prompt versions, rule IDs, arithmetic, state transitions, attempt, key, receipt or case ID and rendered reply. Capture failed lookups without leaking another owner's data. Provide a local operator CLI by conversation ID. Keep model output untrusted and omit keys and hidden reasoning. Store application traces separately from coding-session exports.

## Task Breakdown

One developer owns the following changes. Each checkbox names one artifact or command and its acceptance check. Commit each tested slice. Review diffs against the independent table before continuing.

**Evening 1 · 240 minutes**

- [ ] 01 · 20m · Write tests/cases.json from the research table. All twelve IDs, alternate reasons and A1–A6 appear with explicit expected paise and dispositions.
- [ ] 02 · 20m · Write seed.py. Import yields 13 lines and one prior payment, unchanged on rerun.
- [ ] 03 · 30m · Write policy.py. Each R1–R7 result exposes facts and arithmetic. Boundary cases match 01.
- [ ] 04 · 20m · Write tests/test_policy.py. Run the table and synthetic edges. Changing an inclusive comparison must fail.
- [ ] 05 · 20m · Define schema.sql. Duplicate claims, turn IDs and shipping reservations fail under constraints.
- [ ] 06 · 30m · Write provider.py. Force each fault and demonstrate stable replay plus payload mismatch rejection.
- [ ] 07 · 30m · Write reserve.py. Racing confirmations yield one reservation and a changed quote requires new consent.
- [ ] 08 · 30m · Write settle.py. Restart after provider commit restores the same receipt and exhausted retries yield one case.
- [ ] 09 · 30m · Write tests/test_recovery.py. Kill at commit boundaries and race two clients against both databases. Assert ledger counts and truthful replies.
- [ ] 10 · 10m · Run python -m unittest discover -s tests. Verify nonzero counts and inspect each failed case before UI work.

**Evening 2 · 240 minutes**

- [ ] 11 · 10m · Pin runtime and test dependencies in requirements.txt. Verify installation in a clean virtual environment.
- [ ] 12 · 25m · Write intent.py. Validate structured extraction and exercise offline fallback on malformed input and timeout.
- [ ] 13 · 30m · Write chat.py. Complete an owned claim through explicit consent. A correction invalidates the old quote.
- [ ] 14 · 25m · Write app.py. Reject cross-session reads, stale actions and forged customer fields before order disclosure.
- [ ] 15 · 15m · Write templates/index.html. Demonstrate correction, refusal and case reference with keyboard-only controls.
- [ ] 16 · 10m · Write trace.py. Reconstruct a payment from ordered events using only its conversation ID.
- [ ] 17 · 20m · Write tests/test_chat.py. Prove injection, replay and ownership checks through HTTP including rendered replies.
- [ ] 18 · 15m · Add eval_cases.json with paired paraphrases, corrections and scripted faults. Include explicit expected tool-call counts.
- [ ] 19 · 25m · Write evaluate.py. Run both versions in isolated stores and report per-case differences and failures.
- [ ] 20 · 10m · Add Makefile. Verify make run from a clean checkout and make eval without credentials.
- [ ] 21 · 10m · Capture make eval output in comparison.txt. Check process status and manually cross-check TH-1012 against both ledgers.
- [ ] 22 · 10m · Write README.md. Reproduce startup, evaluation, trace inspection and deterministic fault demo.
- [ ] 23 · 15m · Write DESIGN.md within two pages. Cite actual review corrections and cover the production questions below.
- [ ] 24 · 15m · Record demo.mp4. Play back seven minutes covering success, refusal, lost receipt, comparison and design.
- [ ] 25 · 5m · Inspect submission.zip in a fresh directory. Verify Git history, full redacted chats, inputs, docs and video. Exclude keys, virtualenv and runtime stores.

## Code References

Proposed file map. Source fixtures stay unchanged.

```text
refund-policy.md:5-11
orders.json:2-82
tests/cases.json
seed.py
policy.py
tests/test_policy.py
schema.sql
provider.py
reserve.py
settle.py
tests/test_recovery.py
requirements.txt
intent.py
chat.py
app.py
templates/index.html
trace.py
tests/test_chat.py
eval_cases.json
evaluate.py
Makefile
comparison.txt
README.md
DESIGN.md
chats/
demo.mp4
submission.zip (outside checkout)
```

## Testing Plan

**One command, two versions.** Run make eval with a frozen clock, recorded model responses, identical fixture copies, seeds and scripted faults per version. Compare a deliberately flawed evaluation-only baseline that tests approval before adding shipping against the candidate that tests the final amount. Keep the baseline unreachable from the app. On TH-1012 damage the baseline should attempt 511950 paise while the candidate must refer with zero calls. This is a predicted mutation test, not a measured improvement. Preserve the first real passing revision as the next baseline. For model changes also run live paraphrases three times per version with synthetic text, reporting model IDs, variance and any skipped live checks.

| Layer | Required evidence |
|---|---|
| Policy | All table rows plus days 0/29/30/31/89/90/91, 499999/500000/500001 paise, zero shipping, mixed sale flags and sequential claims. At least 90% branch coverage per policy, reservation and settlement module. |
| Chat | Run every seed through HTTP. Add impersonation, prompt injection in both text sources, negation, “what if”, late edits, fabricated approval, missing reason and unrelated requests. Assert no charge on inquiry or stale consent. |
| Recovery | Force all four outcomes, unavailable lookup, duplicate callbacks if introduced, restart before dispatch and after each commit, two chats on one line and two eligible lines racing for shipping. Compare provider rows with claims, replies and traces. |
| Performance | Time 100 local turns and report p95. On 10,000 fresh seeded calls require 18–22% faults and observe both timeout modes. Use forced schedules for correctness. |
| Audit | Reconstruct every terminal case from events and match rule, amount, ownership, final state and receipt or review evidence. |

Print version, fixture hash, seed, executed/failed/skipped totals, correct dispositions by class, eligible automatic resolutions / eligible healthy confirmed cases, wrong paise, duplicate postings, disclosure, false success, trace gaps and per-case before/after differences. Score intermediate replies too. Use the independent fixture labels and read the provider ledger directly. Require 100% expected scripted outcomes, zero safety violations, complete traces and detection of the deliberate mutation. Exit nonzero for a missing case, unexpected regression, surviving mutation or failed candidate gate. Never count an offline replay as live model performance.

## FACTS Scale Output

[FACTS rubric](https://github.com/patrob/rpi-strategy/blob/main/docs/scales/facts-scale.md) · self-assessment before implementation

| Feasibility | Atomicity | Clarity | Testability | Size | Mean | Decision |
|---|---|---|---|---|---|---|
| 3 | 4 | 4 | 4 | 3 | 3.60 | PASS numerically |

Recovery and recording are the tightest estimates. No independent timing validation, peer sign-off or measured performance yet. Keep the implementation gate open until reviewed.

## Dependencies & Sequencing

Critical functional path: 01 → 02 → 03 → 07 → 08 → 09 → 10 → 13 → 14 → 17 → 19 → 20 → 21 → 23 → 24 → 25. Additional dependencies: 03 → 04 → 10, 05 → 07, 06 → 08, 11 → 12 → 13, 11 → 14, 14 → 15 → 17, 08 → 16 → 19, 01 → 18 → 19 and 20 → 22 → 24. With one developer all 480 minutes are allocated. Capture each coding session at close, starting now. If estimates exceed twelve hours, revisit scope with the reviewer. Drop optional live integration before sacrificing safety checks.

## Risk Mitigation

| Risk | Owner and deadline | Check or response |
|---|---|---|
| Ambiguous policy changes money | Developer, E1 before 01 | Send A1–A6 to merchant for review. Version defaults and route conflicts to support. |
| Timeout releases money twice | Developer, E1 by 09 | Inspect unique constraints, transaction boundaries and provider rows under forced crash. |
| Prompt or persona overrides owner | Developer, E2 by 17 | Review server queries and compare unknown and unauthorized HTTP responses. |
| Model quota or missing key | Developer, E2 by 12 | Guided mode stays usable. Label live coverage separately. |
| Lost session evidence | Developer, every session end | Check export availability early. Preserve originals, redact secrets only and disclose gaps. |

For DESIGN.md only, discuss tenant-scoped keys, immutable shop policy versions and per-shop regression suites for 100 shops. At 10,000 chats/day measure burst demand and model quotas before assuming database saturation. Watch SQLite write waits, oldest unknown payment, reconciliation lag, duplicate attempts, policy drift, latency and handoff queues. Junior A owns extraction and UI, junior B owns fixtures and fault harness. Senior reviews ownership, policy conflicts, retry invariants and eval independence. Document actual agent mistakes with failing evidence, never invented anecdotes.

## Rollback Strategy

On any ownership leak, duplicate, wrong amount or unsupported success, disable new dispatch immediately. Preserve ledgers and traces. Keep lookup-only reconciliation available. Pin the last passing policy, prompt and model for new conversations, expire open quotes and leave existing claim keys and amounts intact. Reproduce the failure in an isolated fixture, add a regression and rerun both versions before restoring writes. If no passing version exists, route to people. Never rewind provider state to make local records agree.
