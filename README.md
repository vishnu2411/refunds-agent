# Tamarind Home · local refund agent

With Python 3.12, venv and GNU Make, run **`make run`** from the repository root. The first run downloads the pinned dependencies. Open http://127.0.0.1:5000 in a local browser. Stop with Ctrl+C. The default guided chat works offline after setup.

On Windows CMD, activate your virtual environment, run `python -m pip install -r requirements.txt`, then `python app.py`.

## Demo sign-in

Use these public fictional credentials only in the local demo. The server verifies the password with Werkzeug against the scrypt hashes in demo_hashes.json. Each account maps to a customer ID in orders.json. No customer ID is accepted from the browser to establish identity.

| Email | Demo password |
|---|---|
| meera@example.com | `Linen!204` |
| karthik@example.com | `Brass!318` |
| shabnam@example.com | `Oak!562` |
| daniel@example.com | `Mirror!741` |

Sign in, open a purchase in **My Orders**, then select **Request a refund**. This starts a fresh chat with the order already selected. For a multi-item order, choose a line. Use **My Orders** to return and **Resume chat** to continue the latest conversation. **Sign out** invalidates the session.

| Demo shopper | Select | Try |
|---|---|---|
| Meera | TH-1001 | Changed my mind → Confirm refund. Expect ₹2,400 on a healthy provider. |
| Karthik | TH-1004 | Changed my mind. The clearance rug is final sale. |
| Meera | TH-1009 | Pick the dinner set or the vase. Only the set qualifies for an ordinary return. |
| Daniel | TH-1012 | Wrong item received. Shipping raises the total to ₹5,119.50 and creates a support case. |

For a reproducible lost receipt, start with `DEMO_FAULTS=after make run` and confirm a fresh eligible item. Inspect the chat reference with `.venv/bin/python trace.py CHAT_REFERENCE`. Look for a timeout after commit followed by receipt lookup. Use `DEMO_FAULTS=fail,fail,fail make run` on another unpaid line to see unresolved payment review. Scripts apply to fresh attempts in sequence, then succeed. By default a fresh attempt has a 20% fault probability. Refunds persist across restarts and new chats. Run in a clean checkout for a fresh demo.

**Operator view.** Run `.venv/bin/python trace.py` to list support cases. The local queue records requests for human attention. It sends no messages and grants no approvals. Chat, claims and fake provider ledgers live under ignored `instance/`. Keep all three together. Only use fictional inputs. This is local demo authentication. Production would require private credentials, HTTPS, session expiry and login throttling.

**Language.** Use an order ID, then select or type a reason. The confirmation button binds the current quote for five minutes. Optional GEMINI_API_KEY enables Gemini to suggest a choice from an unrecognized synthetic reason message. That text leaves the local machine when enabled. The model cannot issue a refund. Without a key or on error the page offers guided options.

## Development checks

- `make check` runs Ruff, unittest and branch coverage. Includes ownership, CSRF, quote expiry, concurrent settlement, forced restarts and mocked model responses.
- `make eval` compares two versions over isolated HTTP conversations, then checks 10,000 seeded provider calls. The deliberately flawed version tests approval before shipping. The command fails on unexpected differences, candidate failures or a missed mutation. [Recorded results](comparison.txt) show amounts in paise. No live model is graded.
- [Development phases](DEVELOPMENT.md) · [Policy assumptions](research.md#assumptions) · [Original plan](plan.md) · [Session register](chat/README.md)

The seven written rules are translated into Python in refunds/policy.py. Changing the Markdown alone does not change behavior. Update independent expectations and rerun both commands. Keep the evaluator's mutation isolated from the running application.
