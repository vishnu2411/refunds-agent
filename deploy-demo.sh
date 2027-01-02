#!/usr/bin/env bash
# Google Cloud Shell. This disposable demo loses SQLite data on instance replacement.
set -euo pipefail
cd "$(dirname "$0")"
project=${1:?Usage: bash deploy-demo.sh PROJECT_ID SECRET_VERSION --ephemeral}
version=${2:?Supply a numeric Secret Manager version}
[[ $version =~ ^[1-9][0-9]*$ && ${3:-} == --ephemeral ]] || exit 2
region=${REGION:-asia-south1}
secret=refunds-llm-api-key
account=refunds-agent-sa
identity="$account@$project.iam.gserviceaccount.com"
cloud() { gcloud --project="$project" "$@"; }
cloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com secretmanager.googleapis.com iam.googleapis.com
if ! cloud secrets describe "$secret" >/dev/null 2>&1; then
  cloud secrets create "$secret" --replication-policy=automatic
  echo "Add the Meta key as version 1 in Secret Manager, then rerun."
  exit 1
fi
[[ $(cloud secrets versions describe "$version" --secret="$secret" --format='value(state)') == ENABLED ]]
cloud iam service-accounts describe "$identity" >/dev/null 2>&1 ||
  cloud iam service-accounts create "$account" --display-name="Refund demo runtime"
cloud secrets add-iam-policy-binding "$secret" --member="serviceAccount:$identity" --role=roles/secretmanager.secretAccessor >/dev/null
cloud run deploy tamarind-refunds-demo --source=. --region="$region" \
  --service-account="$identity" --no-allow-unauthenticated --invoker-iam-check \
  --min-instances=0 --max-instances=1 --concurrency=1 --port=8080 \
  --set-secrets="LLM_API_KEY=$secret:$version" \
  --set-env-vars="LLM_MODEL=muse-ember-1.1,LLM_PROMPT_VERSION=reason-2" --quiet
