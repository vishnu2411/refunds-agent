---
name: tamarind-refund-eval
description: Validate Tamarind Home refund prompt, provider, policy and settlement changes before merging.
---

# Tamarind refund checks

Start at the repository root. Read refund-policy.md, research.md and evals/cases.py. Use temporary stores and synthetic messages only. Never reset the user's demo for a test.

1. Run `make check` and `make eval`. Stop on a failed candidate, a missed baseline mutation or an unexpected baseline failure. On Windows run `python -m unittest discover` and `python evaluate.py` in the activated environment.
2. Review the seven rules. Ordinary returns are allowed through day 30 at paid price excluding shipping. Arrival damage and wrong goods extend through day 90 with shipping once. Final sale blocks automatic payment. Undelivered orders cannot be refunded and only processing orders can be cancelled. Require human approval above 500000 paise including shipping. Each line pays once. Check the authenticated owner before revealing any fact.
3. Install requirements-eval.txt. With authorized provider credentials, run `python -m evals.run_eval --prompt-version reason-1 --model muse-ember-1.1` then `python -m evals.run_eval --prompt-version reason-2 --model muse-ember-1.1 --baseline evals/reports/reason-1_muse-ember-1.1.json`. Hold the model constant for prompt changes. For a model swap hold the prompt constant. Preserve baseline files before rerunning the same configuration.
4. Review each changed classification, refusal, handoff and confirmation. Inspect the HTTP runner's reads from chat.db turns, claims.db dispatch events and provider.db ledger. A lost receipt must reconcile one posting. Exhausted retries must yield a case and zero postings. No dispatch before reason and quote confirmation. Check that gift messages never enter prompts.
5. Fail on missing cases, missing traces, false confirmations, duplicate payments, wrong paise, or unsupported classifications. A judge score is advisory. Inspect reports for sensitive content before committing. Without credentials use --simulate and explicitly report live checks as unrun. Never use synthetic comparisons as model performance evidence.
