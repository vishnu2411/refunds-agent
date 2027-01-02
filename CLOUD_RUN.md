# Private disposable Cloud Run demo

Use a dedicated project with billing linked and Google Cloud Shell signed in. This script creates a Cloud Run service, enables APIs, grants a dedicated runtime identity access to one secret and uses Cloud Build and Artifact Registry. Usage can incur charges. The deployer needs permission to enable services, deploy from source, create and act as the runtime identity, and manage this secret. The build identity needs Cloud Run Builder.

**This mode loses chats, claims and payment history on instance replacement.** One instance and concurrency one reduce overlap but cannot guarantee a single persistent ledger across revisions. Use only synthetic data and keep it private. For durable refunds migrate all three databases before deploying.

From the unpacked source directory in Cloud Shell, run the following with the actual project ID and enabled numeric secret version.

```bash
bash deploy-demo.sh PROJECT_ID 1 --ephemeral
```

If the secret is missing the first run creates an empty secret and stops. In Google Secret Manager add the Meta key to refunds-llm-api-key as a version and rerun. Never upload .env. Use a new service name if tamarind-refunds-demo is already used. The region defaults to asia-south1. Review IAM before sharing. A private Cloud Run URL requires authenticated invocation in addition to the app sign-in. For browser access use an authenticated HTTPS front end such as IAP. For a command-line smoke test use Cloud Shell with an authorized invoker account.

```bash
url=$(gcloud run services describe tamarind-refunds-demo --project PROJECT_ID --region asia-south1 --format='value(status.url)')
curl -s -o /dev/null -w '%{http_code}\n' "$url"  # expect access denied
curl -fsS -H "Authorization: Bearer $(gcloud auth print-identity-token)" "$url" | grep 'Sign in'
```
