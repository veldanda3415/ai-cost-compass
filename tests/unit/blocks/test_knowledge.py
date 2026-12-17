from decimal import Decimal

R = "us-central1"
EMBED = "gcp.embeddings.gemini-embedding-001.input"
SCAN_PER_QUERY = "knowledge.bigquery_vector.gb_scanned_per_query"

# Corpus of 2 GB at 1,000,000 tokens per GB = 2,000,000 tokens; 1,000 turns, 1 retrieval each,
# 100 query tokens; re-embed 50% once a month; index 3 GiB.
SIZING = [
    {"item": "knowledge.corpus_gb", "quantity": 2},
    {"item": "knowledge.embedding_tokens_per_gb", "quantity": 1_000_000},
    {"item": "knowledge.index_gb", "quantity": 3},
    {"item": "knowledge.retrievals_per_turn", "quantity": 1},
    {"item": "knowledge.query_tokens_per_retrieval", "quantity": 100},
    {"item": "knowledge.reembed_share_per_refresh", "quantity": 0.5},
    {"item": "knowledge.refreshes_per_month", "quantity": 1},
    {"item": "knowledge.vector_search.nodes", "quantity": 2},
]


def kb(retrieval: str, *extra, grounding: str = "off") -> dict:
    preset = {"retrieval": retrieval, "web_grounding": grounding}
    return {"blocks": {"knowledge": {"preset": preset, "advanced": SIZING + list(extra)}}}


def embedding_lines(r) -> dict[str, tuple]:
    return {p.line.item: (p.line.recurrence, p.cost) for p in r.priced() if p.line.rate_id == EMBED}


def test_none_has_no_lines(run) -> None:
    assert run("knowledge", kb("none")).lines == []


def test_initial_embedding_is_one_time(run) -> None:
    lines = embedding_lines(run("knowledge", kb("rag_engine")))
    assert lines == {
        "knowledge.embedding.initial": ("one_time", Decimal(2)),  # 2M tokens at 1 per 1M
        "knowledge.embedding.refresh": ("monthly", Decimal(1)),  # half of it re-embedded
        "knowledge.embedding.queries": ("monthly", Decimal("0.1")),  # 100,000 query tokens
    }


def test_rag_engine(run) -> None:
    by_rate = run("knowledge", kb("rag_engine")).by_rate()
    assert by_rate[f"gcp.rag_engine.{R}.retrieval_query"] == Decimal(1)  # 1,000 queries
    assert by_rate[f"gcp.rag_engine.{R}.index_storage"] == Decimal(3)


def test_vector_search(run) -> None:
    by_rate = run("knowledge", kb("vector_search")).by_rate()
    assert by_rate[f"gcp.vector_search.{R}.index_storage"] == Decimal(3)
    assert by_rate[f"gcp.vector_search.{R}.node_hour"] == Decimal(480)  # 2 nodes x 240 hours
    assert by_rate[f"gcp.vector_search.{R}.query"] == Decimal(1)


def test_bigquery_vector_scan_lines_live_in_this_block(run) -> None:
    r = run(
        "knowledge",
        kb("bigquery_vector", {"item": SCAN_PER_QUERY, "quantity": 2048}),
    )
    scans = [p for p in r.priced() if p.line.rate_id == f"gcp.bigquery.{R}.on_demand_scan"]
    assert len(scans) == 1 and scans[0].line.block == "knowledge"
    # 1,000 queries x 2,048 GiB = 2,000 TiB, minus the 1 TiB free scan, at 5 per TiB
    assert scans[0].cost == Decimal(1999 * 5)


def test_agent_search(run) -> None:
    by_rate = run("knowledge", kb("agent_search")).by_rate()
    assert by_rate["gcp.agent_search.global.query"] == Decimal(2)
    assert by_rate["gcp.agent_search.global.index_storage"] == Decimal(15)


def test_grounding_below_free_allowance_costs_zero(run) -> None:
    # Every turn grounded: 1,000 queries, all inside the fixture's 1,000 free queries.
    r = run("knowledge", kb("none", grounding="every_turn"))
    [p] = r.priced()
    assert p.line.rate_id == "gcp.grounding.google_search.query"
    assert p.cost == 0 and p.free_tier_used == 1000


def test_grounding_above_free_allowance(run) -> None:
    extra = {"item": "grounding.google_search_queries_per_month", "quantity": 500}
    r = run("knowledge", kb("none", extra, grounding="every_turn"))
    assert r.total() == Decimal(5)  # 500 queries over the allowance at 10 per 1,000


def test_enterprise_and_own_data_grounding(run) -> None:
    r = run(
        "knowledge",
        kb(
            "none",
            {"item": "grounding.enterprise_web_queries_per_month", "quantity": 1000},
            {"item": "grounding.own_data_prompts_per_month", "quantity": 2000},
        ),
    )
    assert r.by_rate() == {
        "gcp.grounding.enterprise_web.query": Decimal(10),
        "gcp.grounding.own_data.prompt": Decimal(4),
    }
