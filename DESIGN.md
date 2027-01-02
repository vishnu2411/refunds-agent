# Tamarind Home · From request to receipt

## 1 / 2   Who can authorize a refund?

A shopper can say “the manager approved it” or paste another customer's order number. Neither changes the signed-in account, the price paid or the provider ledger. I chose a small Flask application with explicit conversation states so a reviewer can follow one decision from browser to receipt.

### Three separate decisions

**Whose purchase?** The server maps a login to a customer, checks ownership and carries the selected SKU into chat. The order file supplies delivery age, sale status and payment history. Checkout notes are untrusted. Each SKU appears once per order. Quantities and partial returns would need immutable line identifiers. A duplicate request stops before asking for another reason.

**What does the policy allow?** Free text gets a reason suggestion that the shopper can correct. Direct choices skip that call. A second model call sees the merchant policy and structured facts. It returns a bounded verdict. Python checks for contradictions and computes integer paise from the paid price. Only a matching affirmative verdict permits a quote. The model has no payment tool. A free-form agent could invent a receipt, while a keyword classifier could confuse “I dropped it” with arrival damage. The current compromise still duplicates policy semantics in validation.

**Did money move?** Explicit confirmation binds a short-lived quote to a snapshot of the order, reason, policy and history. A transaction rechecks that snapshot and reserves the order line. The provider has its own SQLite ledger and unique key. After a timeout the service looks up that key before dispatching again. A matching receipt permits success. Missing evidence or three exhausted attempts lead to review. Startup revisits unresolved claims. A human can use trace.py with the chat reference to connect turns, rules, amounts and settlement events.

### Questions that changed the design

Does damage override final sale? I send conflicts to review. Does splitting a basket avoid approval? I count cumulative refunds including shipping, with approval above ₹5,000. Shipping is paid once. Days 30 and 90 are inclusive. Age comes from the fixture. An unshipped cancellation goes to support because this demo has no cancellation service. These assumptions need merchant sign-off.

### What review caught

The first interface let shoppers choose identities. Trying the flow exposed that flaw and two others. Chat asked again for the selected item and requested a reason for an already refunded planter. The revised flow uses authenticated orders, carries the line forward and checks history first. Account, mixed-line and repeat-planter tests preserve those corrections. The credentials are public fixtures. They provide no real account assurance.

<div style="page-break-after: always"></div>

# Tamarind Home · Evidence and limits

## 2 / 2   What would make this unsafe to ship?

### The score hid three regressions

Holding muse-ember-1.1 and the eligibility prompt fixed, Reason-2 passed 172/177 live conversations against 143/177 for Reason-1. Three payment scenarios became less reliable. Reviewing individual dispatch counts changed the diagnosis. All five candidate misses stopped before a provider call, including one expected ₹2,400 payment. Four went to review and one asked for clarification. The trace cannot distinguish transport errors from invalid model output. Timing alone cannot establish cause.

Across both versions the recorded 144 postings matched the expected payments with no observed duplicates or unauthorized transfers. Isolated conversations cannot prove idempotency under contention. Separate tests race confirmations, interrupt settlement across restart and check receipt mismatches. An offline mutation that ignores shipping at the approval boundary fails on ₹4,999.50 plus ₹120. This catches a consequential error that a high average score could conceal.

### Code review and change control

The separation between chat, policy and settlement makes faults independently testable. The weakest contract is extracting two day windows in document order with regular expressions. A reordered policy can silently swap meanings. Before accepting merchant edits I would introduce named, versioned fields, require review of a rendered policy diff and replay boundary and adversarial cases. Pin policy and model versions per decision. Block releases for any unsafe transfer or false receipt. Review missed payments separately from safe refusals. Retain sanitized failure categories without retaining raw model payloads.

### A hundred shops and ten thousand conversations a day

The average is only one new conversation every 8.6 seconds. Bursts and multiple turns matter. A slow network call holds the process-wide lock, blocking unrelated shoppers. First measure lock wait, then serialize per conversation with version checks. Move claims to a transactional shared database and run reconciliation in workers. Require durable provider idempotency and lookup. Namespace every session, order, policy, credential, job and payment key by tenant. Test cross-shop access using identical order numbers.

Alert immediately on ledger mismatches, duplicate attempts that produce multiple receipts and cross-tenant access. Track oldest unresolved claim, handoff queue age, model timeouts, p95 turn time and spend per resolved conversation by shop and version. Review a sample of refusals. A quiet payment dashboard can mask an agent that escalates everything.

### Splitting the work

One junior owns authenticated order selection, trace views and privacy tests. The other owns provider fault scripts, repeatable evaluations and report diffs. They share a scenario contract and review each other's fixtures. I would personally review ownership checks, quote freshness, transaction boundaries, failure recovery, policy assumptions and independent expected amounts before approving release.
