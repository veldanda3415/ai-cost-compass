# Contract: request, options and result

This is the one contract shared by the MCP server, the HTTP routes, the ADK agent and the later web page. The pydantic models in `src/ai_cost_compass/request.py`, `options.py` and `result.py` are the source of truth; the JSON Schemas in `schema/` are generated from them.

## 1. The request (`EstimateRequest`)

Full example: `examples/support_chatbot.json`.

| Field | Type | Required | Default | Notes |
|---|---|---|---|---|
| `schema_version` | string | no | `"1.0"` | Reject unknown major versions |
| `provider` | string | no | `"gcp"` | Selects `providers/<provider>/`. Only `gcp` exists now |
| `as_of` | date | no | today (UTC) | Rates in effect on this date are used |
| `region` | string | no | template default, else `us-central1` | |
| `currency` | string | no | `"USD"` | Only USD supported; anything else is a validation error |
| `workload` | object | **yes** | | See below |
| `blocks` | object | no | template presets | Keys: `ai_models`, `knowledge`, `data`, `compute`, `network_ops` |
| `extras` | list | no | `[]` | Added services from the Billing catalog |

### `workload`

| Field | Type | Default |
|---|---|---|
| `template` | enum: `support_chatbot`, `workflow_operator`, `research_analyst`, `multi_agent_orchestrator`, `batch_extraction`, `document_qa`, `coding_assistant`, `text_to_sql`, `voice_agent`, `content_generation`, `custom` | `support_chatbot` |
| `size` | enum: `small`, `mid`, `large`, or absent | none. Sets conversations per day and, block by block, dropdowns and advanced items (options file `sizes`) |
| `conversations_per_day` | Quantity | the size's, else the template default (1,000 for support chatbot) |
| `turns_per_conversation` | Quantity | template default (6) |
| `days_per_month` | number | 30 |

### Each block (`BlockInput`)

```json
{ "preset": { "<dropdown>": "<value>" }, "advanced": [ { "item": "<item id>", "quantity": <Quantity>, "unit": "<optional>" } ] }
```

- `preset`: a map from dropdown id to an allowed value from `options.yaml`. Missing dropdowns take the template's value, then the options default.
- `advanced`: items from that block's advanced list in `options.yaml`. An item that a preset also sets is overridden.
- Unknown dropdown ids, values or item ids are validation errors that name the allowed values.

### `Quantity`

Either a plain number (used as low, likely and high) or `{"low": n, "likely": n, "high": n}` with `low <= likely <= high`. All must be non-negative.

### `extras` (`ExtraService`)

```json
{ "catalog_service": "Pub/Sub", "sku_id": "<from search_catalog>", "quantity": <Quantity>, "unit": "GiB" }
```

The SKU must exist in the snapshot's catalog section; the unit must match the SKU's usage unit after conversion (see `docs/COST_MODEL.md`).

### Resolution order

Template defaults, then dropdown presets, then advanced items, then extras. Each layer overrides the one before. A company size (`workload.size`) sits between the template and the request in each layer: its dropdowns override the template's and the request's override the size's; its advanced items come after the template's and before the request's. A size block with `unless` (for example `{bigquery_pricing: none}`) is skipped when the template and request resolve to that value. Values a size sets have source `preset`. A size's settings do not count against "networking left at defaults", so the estimated network overhead still applies. Every resolved quantity line records its `source`: `template`, `preset`, `user` or `derived` (computed by the engine, such as the estimated network overhead).

## 2. The options file (`providers/gcp/options.yaml`)

The options file drives the presets, the MCP `list_options` tool, the ADK agent and the later web page. Shape:

```yaml
version: 1
provider: gcp
workload:
  template:
    values: [support_chatbot, workflow_operator, research_analyst, multi_agent_orchestrator, batch_extraction, document_qa, coding_assistant, text_to_sql, voice_agent, content_generation, custom]
    default: support_chatbot
  conversations_per_day:
    values: [100, 1000, 10000, 100000]
    default: 1000
    allow_custom: true
  turns_per_conversation:
    values: [3, 6, 12]
    default: 6
blocks:
  ai_models:
    label: AI models
    dropdowns:
      prompt_size:
        label: Prompt size per turn
        default: medium
        values:
          medium:
            label: Medium
            sets:
              model.input_tokens_per_turn: {low: 1500, likely: 3000, high: 6000, unit: tokens, cost_direction: up}
          small: { ... }
          large: { ... }
    advanced:
      - id: model.thinking_tokens_per_turn
        unit: tokens
        cost_direction: up
        description: Thinking (reasoning) tokens per turn, billed as output
```

Rules:

- Every preset value lists the quantities it sets, each with `low`, `likely`, `high`, `unit` and `cost_direction` (`up` means more of it costs more; `down` means more of it costs less, such as cache hit share).
- The basis for the preset numbers is written at the top of the options file; change them when real traffic is known.
- The `model` dropdown under `ai_models` has no fixed list: its values are the models priced in the snapshot, so it never goes stale. It also accepts the aliases in the options file (`gemini-flash`, `claude-sonnet`, `llama`, ...) and a tier written `<family>:<tier>` (`google:medium`, `anthropic:high`, `llama:low`); the default is `google:medium`. The tiers are worked out from the options file's `models` list and the snapshot's prices (docs/COST_MODEL.md section 3.1) and are listed by `list_options` under `model_families`.
- `item_aliases` maps old advanced item ids to current ones: requests that still use `gemini.*` ids (renamed to `model.*` in T37) resolve unchanged.

### Dropdowns per block (default first)

| Block | Dropdown | Values |
|---|---|---|
| ai_models | `model` | google:medium (default), any `<family>:<tier>`, an alias, or a model id in the snapshot |
| ai_models | `prompt_size` | medium, small, large |
| ai_models | `answer_length` | short, medium, long |
| ai_models | `caching` | some, none, heavy |
| ai_models | `tier` | standard, flex_batch, priority |
| knowledge | `retrieval` | rag_engine, none, vector_search, bigquery_vector, agent_search |
| knowledge | `corpus_size` | 10gb, 1gb, 100gb, 1tb |
| knowledge | `refresh` | monthly, weekly, daily |
| knowledge | `web_grounding` | off, some_turns, every_turn |
| data | `bigquery_pricing` | on_demand, none, standard_slots, enterprise_slots |
| data | `scanned_per_month` | 1tb, 100gb, 10tb, 100tb |
| data | `stored` | 1tb, 100gb, 10tb, 100tb |
| data | `loaded_per_day` | none, 10gb, 100gb, 300gb, 1tb (Storage Write API GiB a month, 30x the daily figure) |
| data | `dashboards` | none, looker_studio, looker_studio_pro |
| compute | `runs_on` | agent_engine, cloud_run, cloud_run_functions, gke_autopilot |
| compute | `size` | medium, small, large |
| compute | `always_on` | scale_to_zero, one_warm, two_warm |
| compute | `seconds_per_turn` | 5, 2, 15 |
| network_ops | `exposure` | public_lb, internal_only, api_gateway |
| network_ops | `private_link` | none, ha_vpn, interconnect |
| network_ops | `egress` | low, medium, high |
| network_ops | `observability` | basic, standard, heavy |

Note: the example request uses `private_link: ha_vpn` deliberately to exercise the VPN lines; the option default is `none`.

### Advanced items per block

Item ids are dotted, stable and provider-scoped. Minimum set:

- **ai_models**: `model.role.router.share`, `model.role.main.share`, `model.role.reasoning.share` (each with a `model` attribute), `model.input_tokens_per_turn`, `model.output_tokens_per_turn`, `model.thinking_tokens_per_turn`, `model.cache_hit_share`, `model.cache_write_share`, `model.long_context_share`, `model.endpoint` (global or regional), `model.batch_share`, `model.cache_storage_token_hours`.
- **knowledge**: `knowledge.embedding_model`, `knowledge.embedding_tokens_per_gb`, `knowledge.corpus_gb`, `knowledge.chunks_stored`, `knowledge.index_gb`, `knowledge.retrievals_per_turn`, `knowledge.query_tokens_per_retrieval`, `knowledge.reembed_share_per_refresh`, `knowledge.refreshes_per_month`, `grounding.google_search_queries_per_month`, `grounding.enterprise_web_queries_per_month`, `grounding.own_data_prompts_per_month`, `grounding.share_of_turns`.
- **data**: `bigquery.scanned_tb_per_month`, `bigquery.slots.baseline`, `bigquery.slots.autoscale_max`, `bigquery.slots.hours_per_month`, `bigquery.storage.active_gb`, `bigquery.storage.long_term_gb`, `bigquery.storage.billing_model` (logical or physical), `bigquery.streaming_gb`, `gcs.standard_gb`, `gcs.nearline_gb`, `gcs.coldline_gb`, `gcs.archive_gb`, `looker_studio_pro.seats`.
- **compute**: `compute.vcpu_per_instance`, `compute.gib_per_instance`, `compute.min_instances`, `compute.max_instances`, `compute.seconds_per_turn`, `compute.cpu_always_allocated`, `gke.vcpu_requested`, `gke.gib_requested`, `sessions.events_per_turn`, `memory_bank.reads_per_turn`, `memory_bank.writes_per_turn`, `memory_bank.stored_gb`, `compute.tool_services` (list of extra Cloud Run services, each with vcpu, gib, seconds_per_turn).
- **network_ops**: `network.lb.forwarding_rules`, `network.lb.data_processed_gb`, `network.armor.policies`, `network.armor.rules`, `network.armor.requests_millions`, `network.vpn.tunnels`, `network.vpn.hours_per_month`, `network.vpn.data_gb`, `network.interconnect.attachments`, `network.interconnect.capacity_gbps`, `network.interconnect.data_out_gb`, `network.nat.gateways`, `network.nat.data_gb`, `network.dns.zones`, `network.dns.queries_millions`, `network.psc.endpoints`, `network.psc.data_gb`, `network.egress.intra_region_gb`, `network.egress.inter_region_gb`, `network.egress.internet_gb`, `ops.logging_ingest_gb`, `ops.trace_spans_millions`, `ops.monitoring_metric_mib`, `ops.model_armor_share_of_prompts`.

## 3. The result (`EstimateResult`)

```json
{
  "summary": {
    "monthly": {"low": "0.00", "likely": "0.00", "high": "0.00"},
    "per_conversation": {"low": "...", "likely": "...", "high": "..."},
    "per_1000_conversations": {"low": "...", "likely": "...", "high": "..."},
    "one_time_setup": {"low": "...", "likely": "...", "high": "..."},
    "currency": "USD",
    "snapshot_date": "2026-12-17",
    "as_of": "2026-12-17",
    "unpriced_lines": 0,
    "disclaimer": "List prices as of the snapshot date. No negotiated discounts, committed use or credits.",
    "scope": "Phase 1 covers Google Cloud only. AWS, Azure and other AI platforms are planned for later phases."
  },
  "blocks": [
    {"block": "ai_models", "label": "AI models", "low": "...", "likely": "...", "high": "...", "share_of_likely": 0.42}
  ],
  "lines": [
    {
      "block": "ai_models",
      "item": "model.input.uncached",
      "label": "Gemini Flash input tokens (uncached)",
      "quantity": {"low": 0, "likely": 0, "high": 0},
      "unit": "tokens",
      "rate_id": "gcp.model.<model>.input.standard.global.le_200k",
      "rate": "0.00",
      "rate_unit": "per 1,000,000 tokens",
      "free_tier_used": {"low": 0, "likely": 0, "high": 0},
      "cost": {"low": "...", "likely": "...", "high": "..."},
      "recurrence": "monthly",
      "quantity_source": "preset",
      "origin": "curated",
      "source_url": "https://...",
      "verified_on": "2026-12-17",
      "priced": true
    }
  ],
  "assumptions": [
    {"item": "model.cache_hit_share", "block": "ai_models", "label": "Share of input tokens served from the context cache", "value": {"low": 0.1, "likely": 0.3, "high": 0.5}, "unit": "share", "source": "preset", "preset": "caching = some", "sentence": "Share of input tokens served from the context cache: 30% (10% to 50%; preset caching = some)."}
  ],
  "drivers": [
    {"item": "model.input_tokens_per_turn", "block": "ai_models", "monthly_swing": "...", "note": "Moving only this input from low to high changes the monthly total by this much"}
  ],
  "biggest_line": {"item": "...", "likely": "..."},
  "warnings": [
    {"code": "rate_changes_soon", "message": "...", "rate_ids": ["..."]}
  ],
  "echo": { "...": "the fully resolved request" }
}
```

- Money values are strings of `Decimal` in JSON, rounded to cents for display fields and kept full precision in an optional `exact` field if needed.
- `recurrence` is `monthly` or `one_time`. One-time lines (initial corpus embedding) are summed into `summary.one_time_setup`, not the monthly total.
- `priced` is false when the rate is still `null` in the snapshot. Unpriced lines cost zero, are counted in `summary.unpriced_lines`, and raise an `unpriced_rates` warning.
- `origin` is `curated`, `catalog` or `derived`.
- `assumptions` says what the estimate rests on, in order: the workload (template, conversations per day, turns per conversation, days per month, region), the model for each role in use, the service tier and the endpoint, then block by block the product dropdowns and the inputs that changed a priced line, then the added services. An input is listed when moving it changes a billable line of the likely run; inputs that are 0 in every run are listed only when the request set them. `value` holds a quantity's low, likely and high (the same numbers the lines use), `text` a chosen name such as a model or region, `source` is `template`, `preset`, `user` or `derived` (as `CostLine.quantity_source`) and `preset` names the dropdown value that set it. `sentence` is generated from the input's description and value, never written by a model. `compare` returns the base's assumptions once and, for each variant, only the ones it changes; `compare_models` returns the assumptions every row shares once and, for each row, only its own (usually the model).

### Warning codes

| Code | When |
|---|---|
| `rate_changes_soon` | A rate used changes within 90 days of `as_of` |
| `long_context` | Some turns exceed the long-context threshold |
| `quantity_out_of_bounds` | A quantity is outside the sanity bounds in `options.yaml` |
| `catalog_match_by_name` | An extra was matched by service name rather than an exact SKU |
| `unpriced_rates` | One or more rates are still null |
| `estimated_network_overhead` | Networking was left at defaults and the overhead line was added |
| `wide_range` | High is more than 3x low; names the top driver |
| `rate_fallback` | A model has no batch, cached-input or cache-write price, so those tokens use the same model's normal rate |

### Comparing models (`CompareModelsRequest`, `CompareModelsResult`)

`{request, models}` prices one workload on several models. Each name in `models` is a model id, an alias or a `<family>:<tier>`; with no list, the request's own main model comes first, then every high, medium and low tier of the families compared by default (all but `google-live`, whose Live API models price speech and need a regional endpoint), each model once. The six-variant limit of `compare` does not apply. Each model becomes a `compare` variant that sets `blocks.ai_models.preset.model`, so it is priced exactly as `compare` would price it; only the main role's model changes, router and reasoning roles keep their own.

Each row has `model` (as asked), `model_id`, `label`, `family`, `tiers` (every `<family>:<tier>` it fills), `rank`, `monthly`, `per_turn` (rounded to 1/100 of a cent), `per_conversation`, `delta` (against the first model in the list), `unpriced_lines` and `warnings` (codes). `skipped` lists models that cannot be priced for this request, with the reason (for example a regional endpoint a partner model does not offer). The result always carries `quality_assessed: false` and a note: it ranks cost only, and quality needs the user's own evaluation set.

### Quick estimate by company size (`QuickEstimateRequest`, `QuickEstimateResult`)

`{use_case, template?, provider?, region?, as_of?}` prices a use case described in words, with no volumes, at every company size, so the answer to a vague question is the same in every client. With no `template`, the server picks one: each template lists `keywords` (a trailing `*` matches any word starting with it); the template with the most matches wins, the general `quick.default_template` loses every tie and is used when nothing matches. Each size is priced as `{workload: {template, size}}`. The options file's `quick.variants` are tried on `quick.reference_size` (mid); a variant that saves nothing, does not fit the template or leaves more lines unpriced is dropped.

The result has `template`, `template_label`, `template_description`, `template_source` (`user`, `keywords` or `default`), `matched_keywords` (the user's words that matched), `sizes` (each with `size`, `label`, `description`, `data_summary`, `conversations_per_day`, `monthly`, `per_conversation`, `one_time_setup`, `blocks`, `unpriced_lines` and the full `request` it was priced with), `reference_size`, `cheaper_versions` (each `{name, monthly, saving}` with `saving` positive), the reference size's `assumptions`, `biggest_line` and `warnings`, `not_included`, `snapshot_date`, `as_of`, `disclaimer`, `scope` and `answer_markdown`: the whole answer, written by the server from these fields. Clients show `answer_markdown` as it is.

Every result (`Summary`, `CompareResult`, `CompareModelsResult`, `QuickEstimateResult`) carries `scope`, the provider's `scope_note`.

## 4. MCP tools

Tools are listed in this fixed order. Each tool's description says that figures are list prices as of the snapshot date, with no negotiated discounts.

| Tool | Input | Output |
|---|---|---|
| `quick_estimate` | `request: QuickEstimateRequest` | `QuickEstimateResult` (structured); the text content is `answer_markdown` |
| `estimate` | `request: EstimateRequest` | `EstimateResult` (structured) plus a short text summary |
| `compare` | `request: EstimateRequest`, `variants: [{name, overrides: partial EstimateRequest}]` (1 to 6) | Ranked variants by likely monthly total, each with low/likely/high, delta vs base, and the lines that changed |
| `compare_models` | `request: EstimateRequest`, `models: [str]` (optional, up to 60) | `CompareModelsResult`: one row per model ranked by likely monthly total, each with low/likely/high, cost per turn and per conversation, the change against the first model, the tiers it fills and its warning codes; `skipped` lists models that cannot be priced for this request; `quality_assessed: false` |
| `list_options` | none | Workload row, five blocks, dropdowns, values, defaults, advanced items, templates, model list from the snapshot, model details and the high/medium/low tier of each family |
| `search_catalog` | `text: str`, `limit: int = 10` | Matching catalog SKUs: sku_id, service, description, unit, rate, source |
| `pricing_sources` | none | Snapshot date, rate counts by family and origin, unpriced count, source pages, known gaps |

## 5. HTTP routes (same app as the MCP HTTP transport)

| Route | Body or query | Response |
|---|---|---|
| `POST /quick-estimate` | `QuickEstimateRequest` | `QuickEstimateResult` |
| `POST /estimate` | `EstimateRequest` | `EstimateResult` |
| `POST /compare` | `{request, variants}` | compare result |
| `POST /compare-models` | `{request, models?}` (`CompareModelsRequest`) | `CompareModelsResult` |
| `GET /options` | none | same as `list_options` |
| `GET /catalog?q=pub/sub&limit=10` | query | same as `search_catalog` |
| `GET /healthz` | none | `{"status": "ok", "snapshot_date": "..."}` |
| `/mcp` | MCP streamable HTTP | MCP |

No route keeps state between requests.
