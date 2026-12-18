#!/usr/bin/env bash
# Deploy the ai-cost-compass HTTP service to Cloud Run from source.
#
#   PROJECT_ID=my-project bash deploy/cloud_run/deploy.sh            # deploy
#   PROJECT_ID=my-project bash deploy/cloud_run/deploy.sh --dry-run  # print the commands only
#
# Env: PROJECT_ID (required), REGION (default us-central1), SERVICE (default ai-cost-compass).
# The service needs IAM to call (--no-allow-unauthenticated) and scales to zero.
set -euo pipefail

DRY_RUN=0
for arg in "$@"; do
  case "$arg" in
    --dry-run) DRY_RUN=1 ;;
    -h|--help) sed -n '2,9p' "$0"; exit 0 ;;
    *) echo "unknown argument: $arg" >&2; exit 2 ;;
  esac
done

if [[ -z "${PROJECT_ID:-}" ]]; then
  echo "PROJECT_ID is not set. Run: PROJECT_ID=<your-project> bash $0 [--dry-run]" >&2
  exit 1
fi
REGION="${REGION:-us-central1}"
SERVICE="${SERVICE:-ai-cost-compass}"

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"

run() {
  printf '+'; printf ' %q' "$@"; printf '\n'
  if [[ "$DRY_RUN" -eq 0 ]]; then
    "$@"
  fi
}

cd "$ROOT"
run gcloud run deploy "$SERVICE" \
  --source . \
  --project "$PROJECT_ID" \
  --region "$REGION" \
  --no-allow-unauthenticated \
  --min-instances 0 \
  --max-instances 3 \
  --cpu 1 \
  --memory 512Mi \
  --port 8080 \
  --quiet

if [[ "$DRY_RUN" -eq 1 ]]; then
  run gcloud run services describe "$SERVICE" --project "$PROJECT_ID" --region "$REGION" \
    --format 'value(status.url)'
  echo "dry run: nothing was deployed"
  exit 0
fi

URL="$(gcloud run services describe "$SERVICE" --project "$PROJECT_ID" --region "$REGION" \
  --format 'value(status.url)')"
echo "Service URL: $URL"
echo "MCP endpoint: $URL/mcp"
