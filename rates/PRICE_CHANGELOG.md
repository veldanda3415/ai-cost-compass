# Price changelog

Dated entries are prepended by the weekly refresh workflow (`.github/workflows/refresh-prices.yml`)
and by humans when they verify or change a curated rate. Newest first.

## Unreleased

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
