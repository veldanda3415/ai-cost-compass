# Cost model

How the engine turns a resolved request into money. Every rate, free-tier allowance and tier boundary comes from the snapshot; nothing in this file is a price. Where this file names an allowance (such as a monthly free scan), the amount lives in the rate row's `free_tier` field and is filled in by a human.

## 1. Rate records

One row per price, in `rates/gcp/*.yaml` (curated) or pulled from the Billing Catalog (catalog).

| Field | Meaning |
|---|---|
| `id` | Stable key, for example `gcp.gemini.<model>.input.standard.global.le_200k` |
| `provider` | `gcp` |
| `family` | `model_tokens`, `grounding`, `knowledge`, `data`, `compute`, `network`, `operations`, `extra` |
| `product`, `model` | Human names, for example Gemini Flash |
| `dimension` | `input`, `cached_input`, `output`, `cache_storage`, `grounding_query`, `vcpu_hour`, `gib_hour`, `gib_month`, `tib_scanned`, `slot_hour`, `request`, `gb_processed`, `tunnel_hour`, ... |
| `tier` | `standard`, `priority`, `flex_batch`, or `none` |
| `endpoint` | `global`, `regional`, or `none`; `region` when regional |
| `context_band` | `le_200k`, `gt_200k`, or `none` (threshold read from the row, not hard-coded) |
| `unit`, `unit_size` | For example `tokens`, `1000000` |
| `price_usd` | Decimal or `null` until verified |
| `tiers` | Optional list of `{from, to, price_usd}` for tiered pricing |
| `free_tier` | Optional `{quantity, unit, scope: account or project or billing_account, period: month}` |
| `effective_from`, `effective_to` | Dates; `effective_to` may be open |
| `source_url`, `verified_on`, `verified_by`, `notes` | Provenance |
| `origin`, `sku_id` | `curated` or `catalog`; SKU when from the catalog |

Lookup rules:

- `get_rate(id, as_of)` returns the row whose `effective_from <= as_of < effective_to`. No row: raise `RateNotFound` naming the id and date.
- Tier and endpoint never fall back silently. A request for a regional Priority rate that does not exist is an error, not the global Standard rate.
- `upcoming_changes(ids, as_of, days=90)` returns rows whose `effective_from` or `effective_to` falls within the window.

## 2. Common quantities

```
turns_per_month       = conversations_per_day x turns_per_conversation x days_per_month
conversations_per_month = conversations_per_day x days_per_month
hours_per_month       = days_per_month x 24
```

Units are normalised before pricing: tokens, GiB vs GB (1 GiB = 1.073741824 GB), TiB scanned, hours, millions of requests. Every conversion is a named function with a unit test.

## 3. Block formulas

### 3.1 AI models

For each model role r (router, main, reasoning; default is a single main role at share 1.0):

```
turns_r            = turns_per_month x share_r
batch_turns_r      = turns_r x batch_share          (priced at flex_batch tier)
online_turns_r     = turns_r - batch_turns_r        (priced at the chosen tier)
long_turns         = turns x long_context_share     (all tokens of these turns at gt_200k rates)
uncached_input     = turns x input_tokens x (1 - cache_hit_share)
cached_input       = turns x input_tokens x cache_hit_share
output             = turns x (output_tokens + thinking_tokens)   (thinking bills as output)
cache_storage      = cache_storage_token_hours                  (if > 0)
```

Each combination of role, tier, context band and dimension becomes one billable line. `cache_hit_share` has `cost_direction: down`. Emit a `long_context` warning when `long_context_share > 0`.

### 3.2 Knowledge and RAG

```
corpus_tokens       = corpus_gb x embedding_tokens_per_gb
initial_embedding   = corpus_tokens                                  (recurrence: one_time)
reembed_tokens      = corpus_tokens x reembed_share_per_refresh x refreshes_per_month
query_embed_tokens  = turns x retrievals_per_turn x query_tokens_per_retrieval
retrieval_queries   = turns x retrievals_per_turn
grounding_queries   = turns x grounding.share_of_turns   (web_grounding preset sets the share)
```

By backend:

- `rag_engine`: embeddings + retrieval queries + index storage (GiB-month) at RAG Engine rates.
- `vector_search`: embeddings + index storage + serving (node-hours from `knowledge.index_gb` sizing preset) + queries.
- `bigquery_vector`: embeddings + vector search bytes scanned, billed as BigQuery scan lines in this block (not double counted in the data block).
- `agent_search`: queries per 1,000 + index storage.
- `none`: no lines.

Grounding: subtract the monthly free allowance from the row's `free_tier`, then charge per 1,000 queries. Own-data grounding is per 1,000 prompts.

### 3.3 Data and analytics

- `on_demand`: `scanned_tib`, minus the monthly free scan allowance, at the on-demand rate.
- `standard_slots` / `enterprise_slots`: `baseline_slots x hours_per_month + avg_autoscale_slots x autoscale_hours` at the edition's slot-hour rate. The preset sets average autoscale use as a share of `autoscale_max`.
- `none`: no BigQuery compute lines.
- Storage: active and long-term GB-months at logical or physical rates by `billing_model`, after the monthly free storage allowance.
- Streaming / Storage Write API: GB ingested.
- Cloud Storage: GB-month per storage class.
- Looker Studio: free, no line. Looker Studio Pro: seats per month.

### 3.4 Compute and runtime

Size presets set `vcpu_per_instance` and `gib_per_instance`.

- **Agent Engine**: `vcpu_hours = turns x seconds_per_turn x vcpu / 3600 + warm_instances x vcpu x hours_per_month`; GiB-hours the same with memory. Subtract the monthly free hours, once per run. Idle time between turns is not billed when scaled to zero.
- **Sessions and Memory Bank**: event and memory reads and writes per turn x turns, billed per the unit in the rate row; stored GiB-month. Memory generation and embeddings are billed as model tokens in the ai_models block only if the user adds them as advanced items (avoid double counting).
- **Cloud Run** (and Cloud Run functions, which bill as Cloud Run): with CPU only during requests, `vcpu_seconds = turns x seconds x vcpu`, `gib_seconds` likewise, plus requests per million; with CPU always allocated or warm instances, `instances x hours x vcpu` at the instance rate. Apply free tiers once per run.
- **GKE Autopilot**: `pod vCPU and GiB requested x hours x replicas`, plus the cluster management fee per hour with its free-tier credit.
- **Tool services**: each extra Cloud Run service in `compute.tool_services` is priced like Cloud Run with its own size.

### 3.5 Networking and operations

Each advanced item maps to one rate: load balancer forwarding-rule hours and GB processed; Cloud Armor policies, rules and requests; HA VPN tunnel-hours and data; Interconnect attachment-hours and data out; Cloud NAT gateway-hours and GB processed; Cloud DNS zones and queries; Private Service Connect endpoint-hours and GB; egress within region, between regions and to the internet; Logging ingest GB, Trace spans and Monitoring volume after their free allowances; Model Armor on the share of prompts it screens.

**Estimated network overhead.** When `network_ops` is left entirely at defaults with no advanced items, add one `derived` line group: internet egress = `turns x (output_tokens x bytes_per_token)` (bytes_per_token is a tunable constant in `options.yaml`, default 4) plus one default load balancer forwarding rule. Raise the `estimated_network_overhead` warning so nobody reads it as measured.

### 3.6 Added services (extras)

Each extra is priced at its catalog SKU rate with origin `catalog`. If the SKU has tiered pricing, apply the tiers. If the user gave a service name without an exact SKU, pick the best match, price it, and raise `catalog_match_by_name`.

## 4. Free tiers and tiered prices

Applied inside each run, after all lines for the same rate id are summed for the month (so a free allowance is used once per month, not once per line). The free quantity consumed is reported per line in `free_tier_used`, allocated across lines in proportion to their quantity.

## 5. Low, likely and high

- Prices carry no spread. Usage carries the uncertainty.
- Three full runs over the whole request: **low** takes each quantity at its cheaper end (`low` when `cost_direction: up`, `high` when `down`), **likely** takes `likely`, **high** takes the costlier end.
- Because free tiers and tiers are non-linear, each run prices the whole bill from scratch. Never scale one run to get another.
- Read low and high as plausible bounds, not a confidence interval. A simulation with percentile bands is a later version.

## 6. Drivers

For each quantity whose low and high differ: set only it to its costlier end and then its cheaper end, hold everything else at likely, price the whole bill both times, and record the swing in the monthly total. Report the top three by swing, plus the single biggest line in the likely run.

## 7. Compare

Each variant is a partial request deep-merged over the base request (dicts merge, lists replace). Price base and every variant. Rank by likely monthly total ascending. For each variant report the delta against the base for low, likely and high, and the lines whose likely cost changed, with before and after.

## 8. Precision

`Decimal` everywhere with a context precision of at least 28 digits. Round half-even to cents only in the display layer. Shares are `Decimal` too.
