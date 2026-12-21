# Price changelog

Dated entries are prepended by the weekly refresh workflow (`.github/workflows/refresh-prices.yml`)
and by humans when they verify or change a curated rate. Newest first.

## 2026-12-21

- Weekly refresh: 0 added, 9869 removed, 0 changed rates.

## Unreleased

### 2026-12-18: Gemini 3.8 Live (T44)

- 4 rows for Gemini 3.8 Live from the Billing Catalog, us-central1 endpoint only (the Live
  API is not priced on the global endpoint): text input, text output, audio input and audio
  output per 1M tokens. They price the `voice_agent` template, which bills speech at 25
  tokens a second (`audio_tokens_per_second` in `options.yaml`, from the Live API pricing
  page).

### 2026-12-18: partner, open and newer Gemini models (T37)

- Rate ids for model tokens are now `gcp.model.<model>...` (were `gcp.gemini.<model>...`); the
  Gemini 2.5 prices are unchanged.
- 6 newer Gemini models (Gemini 4 Argon, Carbon, Neon and Hydrogen; Gemini 3.8 Flash; Gemini
  3.5 Flash-Lite), 116 rows, priced from the Billing Catalog for the global and regional
  endpoints at the standard, priority and flex/batch tiers. Cache writes on Gemini 4 Neon and
  Hydrogen (4 rows, from the pricing page) take effect on 2027-01-12.
- `rates/gcp/partner_models.yaml`, 175 rows, global endpoint only. From the Billing Catalog:
  Claude Fable 5.2, Opus 5.5 and Sonnet 5.5 (input, cache read, 5-minute cache write, output;
  standard and batch; both context bands), Llama 4 Maverick and Scout, Llama 3.3 70B,
  gpt-oss-120b and 20b, DeepSeek-V4.1-Flash, V3.2 and R1 (0528), three Qwen3 models, GLM-5.2
  and 5.3-Flash, Kimi-K2-Thinking, MiniMax-M2 and Gemma 4 26B. From the partner-models
  pricing page (not in the catalog): Claude Haiku 5.5, GPT 6.3 Astra, 6.2 Sol, 6.1 Terra and
  6.0 Luna, Grok 4.7 and 4.1 Fast Reasoning, Muse Wonder 1.0, Spark 1.3 and Ember 1.1,
  Mistral Medium 3, Small 3.1 and Codestral 2, and DeepSeek-V3.2 batch.
- For review (H8): the catalog prices Claude Opus 5.5 batch input at $2.00 per 1M tokens; the
  pricing page says $2.50. The row follows the catalog.
- Left out: Cyber Permissive, Image, Tuned and Thinking variants, older versions that a
  newer one in the same line replaces, OCR and embedding models.

### 2026-12-17: first real prices

- 119 of the 141 curated rows are priced from the Cloud Billing Catalog API
  (`scripts/refresh_rates.py`): each row names its SKU in `catalog_match` and records the
  `sku_id`; `verified_by: cloud-billing-catalog`.
- 15 rows the catalog does not price are filled from Google's pricing pages, each with the
  page as `source_url` and `verified_by: claude-code (pricing page)`: Agent Engine runtime,
  Sessions and Memory Bank (new unified pricing from 2026-09-01), Looker Studio Pro (now Data
  Studio Pro), API Gateway, Google Search grounding, Flash-Lite cache storage, RAG Engine and
  the Vector Search build and query rows. Missing free-tier amounts for Cloud Run and GKE come
  from their pricing pages.
- 7 rows stay `null` because Google publishes no price: batch-mode cached input for the three
  Gemini 2.5 models (6 rows) and text-embedding-005, which is priced per character.
- Gemini 2.5 regional (us-central1) rows use the global SKUs: the pricing page lists no
  regional price for Gemini 2.5 and the catalog has global SKUs only.
- Curated placeholder rows added for every rate the five blocks price.
