# RPI session register

[001 · Codex · partial visible record](session-001.md) covers onboarding, [research](research.md) and [planning](plan.md). The submission copy lives in [chats](../chats/session-001.md). Native export pending. The phase documents describe design rationale and evidence separately from the transcript.

For each future session assign the next sequence number. Record UTC date, agent, phase, input commit, original export path, redaction status, checks and resulting commits here. Preserve the complete native export under chats/ before closing the task where available. Review for secrets before Git staging. Redact only secrets. Record gaps explicitly. Never substitute a summary for an export.

## RPI decisions

Date | Decision | Context | Alternatives | Rationale | Owner
---|---|---|---|---|---
2026-12-31 | Propose guided confirmation | TH-1012 checkout instruction | Model controls payment | Keep authority in server facts | Codex draft
2026-12-31 | Propose independent provider ledger | Lost receipt after commit | Retry with a new key | Replay must recover the same transfer | Codex draft
2026-12-31 | Mutate approval ordering in eval only | ₹4,999.50 becomes ₹5,119.50 | Aggregate pass rate only | Show one unsafe change explicitly | Codex draft

Evidence commits: 6f3749a inputs, 8484b5d research, 5b69abf plan. No implementation run.

[002 · Codex swarm · partial visible record](session-002.md) · development from 88d0d60. See [phases](../DEVELOPMENT.md) and [evaluation](../comparison.txt). Native export still unavailable. The historical statement about no implementation above applies only to session 001.

[012 · Codex · partial submission record](session-012.md) · audit and packaging from 990d0fc. Native export unavailable. See [audit](../evals/failure-analysis.md).
