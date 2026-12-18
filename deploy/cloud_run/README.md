# Deploy to Cloud Run (optional)

ai-cost-compass is meant to run locally (see the README). This is for anyone who wants to host their own copy; nothing here runs automatically, and the service costs money while it runs.

This deploys one Cloud Run service that serves:

- `/mcp`: the MCP server over stateless streamable HTTP (protocol revision 2026-07-28, and older clients through the handshake)
- `POST /estimate`, `POST /compare`, `GET /options`, `GET /catalog?q=&limit=`, `GET /healthz`

The service reads the price snapshot built into the image. It makes no network calls at run time and keeps no state between requests.

Nothing in this repository deploys automatically.

## Before you start

- A Google Cloud project with billing enabled and the Cloud Run, Cloud Build and Artifact Registry APIs turned on.
- `gcloud` signed in (`gcloud auth login`), with permission to deploy Cloud Run services in that project.

## Deploy

Run this from the repository root. Check the commands first:

```bash
PROJECT_ID=my-project bash deploy/cloud_run/deploy.sh --dry-run
```

Then deploy:

```bash
PROJECT_ID=my-project bash deploy/cloud_run/deploy.sh
```

| Variable | Default | Meaning |
|---|---|---|
| `PROJECT_ID` | required | Google Cloud project |
| `REGION` | `us-central1` | Cloud Run region |
| `SERVICE` | `ai-cost-compass` | Service name |

The script runs `gcloud run deploy --source .`. Cloud Build builds the `Dockerfile`, and the service is created with `--no-allow-unauthenticated` and `--min-instances 0`. At the end the script prints the service URL.

## Call it

Only principals with `roles/run.invoker` can call the service. Send an identity token:

```bash
URL=$(gcloud run services describe ai-cost-compass --region us-central1 --format 'value(status.url)')
TOKEN=$(gcloud auth print-identity-token)

curl -H "Authorization: Bearer $TOKEN" "$URL/healthz"
curl -H "Authorization: Bearer $TOKEN" -H 'content-type: application/json' \
     --data @examples/support_chatbot.json "$URL/estimate"
```

To try it from your laptop without managing tokens, use `gcloud run services proxy ai-cost-compass --region us-central1 --port 8080` and point your client at `http://localhost:8080/mcp`.

MCP clients connect to `$URL/mcp` with the same bearer token. A service account calling it, such as the ADK agent on Agent Engine, needs `roles/run.invoker` on the service. It sends a token whose audience is the service URL.

## What it costs to leave running

With `--min-instances 0`, the service scales to zero. When nobody calls it you pay nothing for compute, only a few cents a month to store the image in Artifact Registry. Each request bills CPU and memory (1 vCPU, 512 MiB) while it runs, and an estimate takes well under a second. The Cloud Run free tier covers light personal use. To remove it, run `gcloud run services delete ai-cost-compass --region us-central1`.

## Run the image locally

```bash
docker build -t ai-cost-compass .
docker run --rm -p 8080:8080 ai-cost-compass
curl http://localhost:8080/healthz
```
