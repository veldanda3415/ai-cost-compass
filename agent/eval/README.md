# cost_architect evaluation

`cost_architect.test.json` is an ADK eval set with three cases:

| Case | What the user asks | Key request fields checked |
|---|---|---|
| `support_bot_bigquery` | A support bot for 2,000 users a day that also queries BigQuery | `template: support_chatbot`, `conversations_per_day: 2000`, `retrieval: rag_engine`, `bigquery_pricing: on_demand` |
| `research_analyst_1tb` | A research analyst over a 1 TB corpus | `template: research_analyst`, `retrieval: vector_search`, `corpus_size: 1tb` |
| `cheapest_design` | The cheapest design for a small support bot | `template: support_chatbot`, `conversations_per_day: 500`, `bigquery_pricing: on_demand` |

`test_config.json` sets the criteria:

- `tool_trajectory_avg_score` (in order, names only): the agent calls `list_options`, then `estimate`, then `compare`. Other calls in between are allowed.
- `request_fields_match` (custom, in `cost_architect/eval_metrics.py`): some `estimate` call carries every key field the case names. Other fields are free.
- `response_mentions` (custom): the final reply mentions low, likely, high and list prices.

The reference replies are placeholders with no figures. Real figures come from the tools at run time.

## Run

Running the eval calls the model, so it needs Gemini API or Vertex AI credentials (see `agent/README.md`) and is billed to that account. From the repository root:

```bash
cd agent
uv run adk eval cost_architect eval/cost_architect.test.json --config_file_path eval/test_config.json --print_detailed_results
```

`uv run pytest tests/unit/test_agent_eval.py` checks that the files load with ADK's eval loader, and that the expected requests are valid, without calling a model.
