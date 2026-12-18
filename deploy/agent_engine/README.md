# Deploy the agent to Agent Engine (optional)

`deploy.py` deploys the `cost_architect` ADK agent to Vertex AI Agent Engine. The deployed agent calls the ai-cost-compass MCP server on Cloud Run over streamable HTTP, and sends a Google identity token with each call.

This is optional: the agent runs locally with `adk web agent` (see `agent/README.md`). Nothing in this repository deploys automatically; deploy only if you want to host your own copy, and remember it costs money while it runs.

## Prerequisites

1. **The Cloud Run service is deployed** (see `deploy/cloud_run/README.md`). Note its URL, for example `https://ai-cost-compass-abc123-uc.a.run.app`.
2. **A service account that can invoke it.** The agent runs as this identity. Grant it `roles/run.invoker` on the Cloud Run service and `roles/aiplatform.user` on the project:

   ```bash
   gcloud iam service-accounts create compass-agent --project my-project
   gcloud run services add-iam-policy-binding ai-cost-compass --region us-central1 \
     --member serviceAccount:compass-agent@my-project.iam.gserviceaccount.com --role roles/run.invoker
   gcloud projects add-iam-policy-binding my-project \
     --member serviceAccount:compass-agent@my-project.iam.gserviceaccount.com --role roles/aiplatform.user
   ```

3. The Vertex AI API is turned on, there is a Cloud Storage bucket for staging, and `gcloud auth application-default login` has been run.

## Deploy

| Variable | Required | Meaning |
|---|---|---|
| `PROJECT_ID` | yes | Google Cloud project |
| `REGION` | yes | Agent Engine region, for example `us-central1` |
| `STAGING_BUCKET` | yes | `gs://` bucket for staging (google-adk 2.17 no longer uses it, but it is still required here so the setup stays complete) |
| `COMPASS_MCP_URL` | yes | `https://<cloud-run-url>/mcp` |
| `COMPASS_MCP_AUDIENCE` | no | Identity token audience; defaults to the origin of `COMPASS_MCP_URL` |
| `COMPASS_AGENT_MODEL` | no | Defaults to `gemini-3.5-flash` |
| `SERVICE_ACCOUNT` | no | Runtime service account from step 2 (without it the default service agent is used, and it needs `roles/run.invoker` instead) |
| `DISPLAY_NAME` | no | Defaults to `ai-cost-compass-agent` |

Check the configuration first. This makes no network call:

```bash
export PROJECT_ID=my-project REGION=us-central1 STAGING_BUCKET=gs://my-staging-bucket
export COMPASS_MCP_URL=https://ai-cost-compass-abc123-uc.a.run.app/mcp
export SERVICE_ACCOUNT=compass-agent@my-project.iam.gserviceaccount.com
uv run python deploy/agent_engine/deploy.py --dry-run
```

Then deploy:

```bash
uv run python deploy/agent_engine/deploy.py
```

The script copies `agent/cost_architect` to a temporary folder. It writes a `.env` there with the `COMPASS_*` settings and `GOOGLE_GENAI_USE_VERTEXAI=TRUE`, adds a `requirements.txt`, and runs `adk deploy agent_engine`. The output ends with the new resource name, `projects/<number>/locations/<region>/reasoningEngines/<id>`.

## Query the deployed agent

From Python, with `google-cloud-aiplatform[agent_engines]` installed:

```python
import vertexai
from vertexai import agent_engines

vertexai.init(project="my-project", location="us-central1")
agent = agent_engines.get("projects/<number>/locations/us-central1/reasoningEngines/<id>")
for event in agent.stream_query(
    user_id="me",
    message="A support bot for 2,000 users a day on Gemini Flash. What will it cost per month?",
):
    print(event)
```

You can also try it in the Agent Engine page of the Google Cloud console.

## Stop the charges

An Agent Engine instance bills for its compute while it is deployed. Model calls are billed separately per token. When you are done, delete it:

```python
agent_engines.delete("projects/<number>/locations/us-central1/reasoningEngines/<id>", force=True)
```

You can also delete it from the Agent Engine page in the console. The Cloud Run service scales to zero on its own; delete it as described in `deploy/cloud_run/README.md`.
