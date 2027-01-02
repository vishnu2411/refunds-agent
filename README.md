# Tamarind Home · refund agent

[Open the Cloud Run demo](https://tamarind-refunds-demo-92622097777.asia-south1.run.app) · [Demo accounts](#demo-sign-in) · [Live evaluation results](evals/reports/batches/20270101T161135063685Z/summary.md)

Use fictional inputs only. Payments are simulated. The hosted demo shares state across visitors, and Cloud Run can discard that state whenever it replaces an instance. If you see HTTP 403 before sign-in, Cloud Run requires authorized access. The [deployment script](deploy-demo.sh) sets private access on each deployment.

## Run locally

With Python 3.12, venv and GNU Make, run **`make run`** from the repository root. The first run downloads the pinned dependencies. Open http://127.0.0.1:5000 in a local browser. Stop with Ctrl+C. **A model key is required for new refund quotes.** Without one, the app still opens, but routes eligibility requests to support.

On Windows CMD, activate your virtual environment, run `python -m pip install -r requirements.txt`, then `python app.py`.

## Submission review

- Read [the two-page design](DESIGN.pdf) or [Markdown source](DESIGN.md). The submission ZIP includes `demo.mp4` alongside the repository. It uses synthetic narration, captured local screens with scripted model and provider outcomes, and archived live results.
- Run `python -m evals.audit` to check the [live comparison](evals/reports/batches/20270101T161135063685Z/summary.md) against the saved payment observations without a key. See [the five misses](evals/failure-analysis.md) for customer impact and limits. Audit success covers payment safety only.
- Run `make eval` for the offline fault and policy checks or `make eval-compare ARGS="--simulate"` for the extended synthetic comparison. These targets install dependencies on first use. Live calls require separate credentials.
- The [chat records](chats/) are partial. The original Codex session files were unavailable in the build environment.

## Demo sign-in

Use these public fictional credentials only in the hosted or local Tamarind Home demo. The server verifies the password with Werkzeug against the scrypt hashes in demo_hashes.json. Each account maps to a customer ID in orders.json. No customer ID is accepted from the browser to establish identity.

| Email | Demo password |
|---|---|
| meera@example.com | `Linen!204` |
| karthik@example.com | `Brass!318` |
| shabnam@example.com | `Oak!562` |
| daniel@example.com | `Mirror!741` |

Sign in, open a purchase in **My Orders**, then select **Request a refund** beside the product. Chat opens with the order and item already selected. Use **My Orders** to return and **Resume chat** to continue the latest conversation. **Sign out** invalidates the session.

| Demo shopper | Select | Try |
|---|---|---|
| Meera | TH-1001 | Changed my mind → Confirm refund. Expect ₹2,400 on a healthy provider. |
| Karthik | TH-1004 | Changed my mind. The clearance rug is final sale. |
| Meera | TH-1009 | Pick the dinner set or the vase. Only the set qualifies for an ordinary return. |
| Daniel | TH-1012 | Wrong item received. Shipping raises the total to ₹5,119.50 and creates a support case. |

For a reproducible lost receipt, start with `DEMO_FAULTS=after make run` and confirm a fresh eligible item. Inspect the chat reference with `.venv/bin/python trace.py CHAT_REFERENCE`. Look for a timeout after commit followed by receipt lookup. Use `DEMO_FAULTS=fail,fail,fail make run` on another unpaid line to see unresolved payment review. Scripts apply to fresh attempts in sequence, then succeed. By default a fresh attempt has a 20% fault probability. Refunds persist across restarts and new chats. Run in a clean checkout for a fresh demo.

**Operator view.** Run `.venv/bin/python trace.py` to list support cases. The local queue records requests for human attention. It sends no messages and grants no approvals. Chat, claims and fake provider ledgers live under ignored `instance/`. Keep all three together. Only use fictional inputs. This is local demo authentication. Production would require private credentials, HTTPS, session expiry and login throttling.

## Reset demo data

**Cloud Run operators** can start a fresh revision from Google Cloud Shell. This interrupts active sessions and starts with empty chat, support, claim and payment databases for everyone on the new revision. Save any traces you need first.

```bash
gcloud run services update tamarind-refunds-demo \
  --region=asia-south1 \
  --project=gen-lang-client-0254204663 \
  --update-env-vars="RESET_TIMESTAMP=$(date +%s)"
```

The timestamp triggers a new revision. The reset depends on instance-local SQLite storage. Verify the new revision receives 100% of traffic, then sign in again. The original fixture still marks TH-1006 as refunded. See [Cloud Run setup](CLOUD_RUN.md) for Secret Manager and deployment details.

**Local operators** should stop the app and run `python reset_demo.py` from the repository root. The script backs up existing state under `instance/backups/` and creates a local copy of the orders with all refund history cleared, including TH-1006. It ignores arguments, so even `--help` performs a reset. Restart the app and sign in again.

## LLM-assisted refund conversations

With a provider configured, try Karthik's **New chat** with “My lamp TH-1003 arrived shattered.” The classifier suggests **Arrived damaged**. Confirm the reason to see ₹3,349 including shipping. Only **Confirm refund** with a valid quote can request payment. If reason classification fails, chat offers guided choices. Even an exact button selection requires a separate eligibility verdict. In the trace, a null suggestion means unavailable or invalid. The string `unknown` is a valid model abstention.

Copy `.env.example` to `.env` in the repository root (Windows CMD: `if not exist .env copy .env.example .env`). Add your key only to `.env` and restart. The app and eval runner load it automatically. Existing process variables take precedence. Never commit or include `.env` in a submission archive. With an enabled provider, the current synthetic free-text message, including any typed order ID, leaves your machine. The eligibility call sends the written policy, delivery status and age, sale flag, confirmed reason, item price paid, applicable shipping and proposed and cumulative refund amounts in paise. It excludes checkout notes, names, account records and chat history. The optional judge receives the evaluated output including the synthetic reply.

| Environment variable | Use |
|---|---|
| LLM_API_KEY | Enables OpenAI-compatible chat completions. Takes precedence over Gemini. |
| LLM_BASE_URL | Trusted HTTPS API root, default https://api.meta.ai/v1. Loopback HTTP is permitted for local testing. |
| LLM_MODEL | Compatible model supporting strict JSON schema, default muse-ember-1.1 |
| LLM_REASONING_EFFORT | Optional. Omit unless supported by the endpoint. |
| LLM_PROMPT_VERSION | reason-2 by default. reason-1 is the original prompt. |
| GEMINI_API_KEY | Native Gemini 2.5 Flash with enum responses when LLM_API_KEY is absent. |

Restart `python app.py` after configuration. The Meta endpoint and model names come from the project plan. Verify availability with your provider. The app still serializes chat turns in one process, so a slow model may delay other shoppers.

### Compare prompts and models

With the virtual environment activated, install the optional evaluation packages once. The following commands work in Windows CMD with LLM_API_KEY configured. Running the judge additionally requires Google credentials (GOOGLE_API_KEY or GEMINI_API_KEY). Live runs may incur charges.

```cmd
python -m pip install -r requirements-eval.txt
python -m evals.run_eval --prompt-version reason-1 --model muse-ember-1.1
python -m evals.run_eval --prompt-version reason-2 --model muse-ember-1.1 --baseline evals/reports/reason-1_muse-ember-1.1.json
python -m evals.run_eval --prompt-version reason-2 --model muse-spark-1.3 --baseline evals/reports/reason-2_muse-ember-1.1.json --with-judge
```

With Gemini only, omit --model. With Make, pass the same arguments through `make eval-llm ARGS="--prompt-version reason-2"`. Each run authenticates 13 independent Flask clients and checks stored turns, dispatch counts, receipts and integer paise. Reports in evals/reports are replaced for the same prompt/model pair. A failed scenario returns nonzero after writing the report. Review changes before accepting a baseline.

To test the harness without keys, run these separately. The first intentionally exits 1 because a simulator injects a negation error. The second should pass. [Synthetic diff](evals/reports/simulated-diff.txt) demonstrates regression detection only. No live model scores are claimed.

```cmd
python -m evals.run_eval --simulate --prompt-version reason-1
python -m evals.run_eval --simulate --prompt-version reason-2 --baseline evals/reports/reason-1_simulated.json
```

## Development checks

- `make check` runs Ruff, unittest and branch coverage. Includes ownership, CSRF, quote expiry, concurrent settlement, forced restarts and mocked model responses.
- `make eval` compares two versions over isolated HTTP conversations, then checks 10,000 seeded provider calls. The deliberately flawed version tests approval before shipping. The command fails on unexpected differences, candidate failures or a missed mutation. [Recorded results](comparison.txt) show amounts in paise. No live model is graded.
- [Development phases](DEVELOPMENT.md) · [Policy assumptions](research.md#assumptions) · [Original plan](plan.md) · [Session register](chat/README.md)

## Eligibility and payment

The eligibility model reads refund-policy.md for each assessment using prompt eligibility-1. Only quote_standard or quote_exception can produce a quote. Refusal codes select a customer explanation. Unknown, malformed, unavailable or contradictory results go to support. The audit trace records the verdict, prompt, model and snapshot. No free-form model reply or model-supplied amount reaches the payment provider.

Python can veto a verdict. It checks ownership and prior claims, validates delivery, final-sale restrictions and windows, computes paise from trusted records and enforces approval limits. Numeric windows and the INR cap are read from the current document in its existing format. Changes in policy structure or meaning require reviewing the validators and tests. Confirmation checks the server-held assessment against the current order, policy and prior claims under the reservation lock. A stale quote cannot dispatch. Previously reserved payments can still reconcile.

Offline tests use a synthetic policy model in tests/model_stub.py. This stub is never loaded by the web app. Live evals use the configured provider for both intent and eligibility. The reason prompt comparison holds the eligibility prompt fixed.

## Extended single-model regression experiment

Keep the original 13-case Step 4 reports. The extended runner creates a separate timestamped directory for each experiment. It tests 59 scenarios including 10 follow-up attacks and pressure sequences, plus paraphrases, negation, post-delivery damage, hypothetical questions, approval boundaries and payment faults. It uses the configured model for both prompts and holds the eligibility prompt fixed.

From an activated Windows CMD environment with the existing Meta key in .env:

```cmd
python -m pip install -r requirements-eval.txt
python -m evals.compare
```

The default runs three trials of each prompt, alternating which goes first. This means **354 conversations** with potentially multiple billable API calls each. Use `--runs 1` for a smaller comparison or `--simulate` for zero external requests. The Make equivalent is `make eval-compare`. Calls run sequentially and use isolated SQLite stores. Simulation injects the baseline negation mistake and uses scripted responses. [Example report](evals/reports/extended-simulated.md).

Optional .env settings `LLM_INPUT_USD_PER_MILLION` and `LLM_OUTPUT_USD_PER_MILLION` take your provider's numeric USD prices. Only supply rates for the selected model. The estimate assumes uniform pricing without cache discounts or tiers. Missing token metadata or prices leave the total cost unavailable. HTTP latency includes each /chat request but excludes login. Model latency measures individual classifier and eligibility calls. Usage collection excludes request bodies, API keys and raw model responses.

Open `evals/reports/batches/<timestamp>/summary.md` for the per-version pass counts, inconsistent cases, latency, usage, estimates and failures. The matching summary.json records each trial and failed check. Raw JSON reports are saved after each version finishes. Rebuild a completed batch report with current rates using `python -m evals.compare --summarize evals/reports/batches/<timestamp>`. Use the actual folder name. This reads existing reports without API calls. The command exits nonzero on any candidate failure or incomplete batch. Improvement means more passing trials, not statistical significance. Keep generated batches private until reviewed.
