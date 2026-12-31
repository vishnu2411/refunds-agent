# Development phases

Each phase ends with a scoped diff review, a negative test, formatting and static checks, and the accumulated test suite. Run `make check` on the integrated tree and `make eval` before release. Keep business logic independent of HTTP, money in integer paise and storage behind explicit interfaces. Use type annotations on domain boundaries. Never trust a model, client or fixture message to authorize a write.

| Phase | Design boundary | Exit evidence |
|---|---|---|
| 1. Import | Immutable domain values | Reject ambiguous lines and invalid currency or precision |
| 2. Eligibility | Pure decision function | Independent expected outcomes for all twelve orders and edge days |
| 3. Provider | Separate durable ledger | Replay and changed payload tests, both timeout modes |
| 4. Settlement | Transactional reservation and reconciliation | Concurrent confirmation and restart produce one posting |
| 5. Conversation | Explicit state transitions, constrained language input | Clarification, correction and stale quote tests |
| 6. Web and trace | Session-scoped access and operator-only records | Ownership, replay, handoff and UI smoke tests |
| 7. Regression | Isolated paired evaluation | Identify approval regression, verify money and replies |

These slices refine [the initial plan](plan.md). Work can proceed concurrently against agreed interfaces. Integrate in dependency order. Keep final design retrospective, publication and video separate from development.
