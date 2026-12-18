# Golden tests

Each file in `cases/` is one worked pricing example copied from a Google Cloud pricing page.
The test prices its request against the **bundled** snapshot and checks the monthly likely
total to the cent.

```yaml
name: Short description of the example
source_url: https://cloud.google.com/...   # the page the example comes from
verified_on: 2026-12-17                    # when you copied it
request: { ... }                           # an EstimateRequest; pin every quantity to plain numbers
expected_monthly_likely: "123.45"          # the page's answer, to the cent
expected_lines:                            # optional: per-rate checks, likely cost to the cent
  - rate_id: gcp.gemini.gemini-2.5-flash.input.standard.global.le_200k
    likely: "12.34"
```

A case is **skipped** (with the reason shown in the test report) when:

- its file name starts with `TODO_`, or
- any rate it uses is still unpriced in the bundled snapshot.

Filling these in is human step H2: copy each worked example from Google's Gemini and
Agent Platform pricing pages, set `source_url` and `verified_on`, remove the `TODO_` prefix,
and make sure it matches to the cent. Never invent the expected numbers.
