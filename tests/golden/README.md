# Golden tests

Each file in `cases/` is one worked pricing example copied from a Google Cloud pricing page.
The test prices its request against the **bundled** snapshot and checks the page's answer to
the cent: the whole monthly total (`expected_monthly_likely`), the cost of the lines that use
given rates (`expected_lines`), or both. Most of Google's examples cover one product, so they
check lines.

```yaml
# Quote the example from the page here, with its section heading.
name: Short description of the example
source_url: https://cloud.google.com/...   # the page the example comes from
verified_on: 2026-12-17                    # when it was copied
request: { ... }                           # an EstimateRequest; pin the quantities the example uses
expected_monthly_likely: "123.45"          # optional: the page's total, to the cent
expected_lines:                            # optional: likely cost of all lines on a rate, to the cent
  - rate_id: gcp.gke.cluster_management_hour
    likely: "0"
```

A case is **skipped** (with the reason shown in the test report) when its file name starts with
`TODO_`, or when any line of its result uses a rate that is still unpriced.

Never invent the expected numbers: they come from the page. Checked on 2026-12-17:

| Page | Worked example | Used |
|---|---|---|
| Kubernetes Engine pricing | cluster fee table with the $74.40 credit | `gke_cluster_fee_free_tier` (account_1). account_2 bills regional clusters, which the credit does not cover; the engine has one cluster-fee row, so it cannot express that case. |
| Agent Search (Vertex AI Search) pricing | index storage, 90 GB billed after the 10 GB free | `agent_search_index_storage` |
| Gemini pricing (generative AI) | only a Provisioned Throughput example for gemini-2.0-flash | not used: the engine does not model Provisioned Throughput |
| Agent Platform pricing (Agent Engine, Vector Search) | Vector Search serving table, rounded to whole dollars | not used: rounded totals cannot be checked to the cent, and the 3-node row does not reproduce |
| BigQuery pricing | storage proration, "1 TiB for a full month ... $23.552" | not used: it ignores the 10 GiB monthly free tier the engine applies |
| Cloud Run pricing | six examples | not used: all in europe-west1; the rates cover us-central1 |
| Cloud Storage, Observability | Storage Intelligence and object contexts; none | not modelled |
