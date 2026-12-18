"""Knowledge and RAG block (docs/COST_MODEL.md section 3.2)."""

from __future__ import annotations

from decimal import Decimal

from ai_cost_compass.engine.price import BillableLine
from ai_cost_compass.pricing.store import RateStore
from ai_cost_compass.providers.gcp.blocks._common import LineBuilder, q
from ai_cost_compass.resolve import ResolvedRequest, hours_per_month, turns_per_month

BLOCK = "knowledge"


def build_lines(
    resolved: ResolvedRequest, values: dict[str, Decimal], snapshot: RateStore
) -> list[BillableLine]:
    b = LineBuilder(resolved, BLOCK)
    turns = turns_per_month(values)
    backend = resolved.presets[BLOCK]["retrieval"]
    model = resolved.choices["knowledge.embedding_model"]

    if backend != "none":
        corpus_tokens = q(values, "knowledge.corpus_gb") * q(
            values, "knowledge.embedding_tokens_per_gb"
        )
        retrievals = turns * q(values, "knowledge.retrievals_per_turn")
        index_gib = q(values, "knowledge.index_gb")

        b.add(
            "knowledge.embedding.initial",
            f"Initial corpus embedding ({model})",
            "knowledge.embedding",
            corpus_tokens,
            "tokens",
            source_item="knowledge.corpus_gb",
            recurrence="one_time",
            embedding_model=model,
        )
        b.add(
            "knowledge.embedding.refresh",
            f"Re-embedding on corpus refresh ({model})",
            "knowledge.embedding",
            corpus_tokens
            * q(values, "knowledge.reembed_share_per_refresh")
            * q(values, "knowledge.refreshes_per_month"),
            "tokens",
            source_item="knowledge.refreshes_per_month",
            embedding_model=model,
        )
        b.add(
            "knowledge.embedding.queries",
            f"Query embeddings ({model})",
            "knowledge.embedding",
            retrievals * q(values, "knowledge.query_tokens_per_retrieval"),
            "tokens",
            source_item="knowledge.retrievals_per_turn",
            embedding_model=model,
        )

        if backend == "rag_engine":
            b.add(
                "knowledge.rag_engine.retrieval",
                "RAG Engine retrieval queries",
                "knowledge.rag_engine.retrieval",
                retrievals,
                "queries",
                source_item="knowledge.retrievals_per_turn",
            )
            b.add(
                "knowledge.rag_engine.storage",
                "RAG Engine index storage",
                "knowledge.rag_engine.storage",
                index_gib,
                "GiB_month",
                source_item="knowledge.index_gb",
            )
        elif backend == "vector_search":
            b.add(
                "knowledge.vector_search.storage",
                "Vector Search index storage",
                "knowledge.vector_search.storage",
                index_gib,
                "GiB_month",
                source_item="knowledge.index_gb",
            )
            b.add(
                "knowledge.vector_search.serving",
                "Vector Search serving node-hours",
                "knowledge.vector_search.serving",
                q(values, "knowledge.vector_search.nodes") * hours_per_month(values),
                "node_hours",
                source_item="knowledge.vector_search.nodes",
            )
            b.add(
                "knowledge.vector_search.queries",
                "Vector Search queries",
                "knowledge.vector_search.queries",
                retrievals,
                "queries",
                source_item="knowledge.retrievals_per_turn",
            )
        elif backend == "bigquery_vector":
            # Vector search bytes scanned are billed as BigQuery scans, in this block only.
            b.add(
                "knowledge.bigquery_vector.scan",
                "BigQuery vector search bytes scanned",
                "knowledge.bigquery_vector.scan",
                retrievals * q(values, "knowledge.bigquery_vector.gb_scanned_per_query"),
                "GiB",
                source_item="knowledge.bigquery_vector.gb_scanned_per_query",
            )
        elif backend == "agent_search":
            b.add(
                "knowledge.agent_search.queries",
                "Agent Search queries",
                "knowledge.agent_search.queries",
                retrievals,
                "queries",
                source_item="knowledge.retrievals_per_turn",
            )
            b.add(
                "knowledge.agent_search.storage",
                "Agent Search index storage",
                "knowledge.agent_search.storage",
                index_gib,
                "GiB_month",
                source_item="knowledge.index_gb",
            )

    # Grounding is independent of the retrieval backend. Free allowances come from the rate row.
    b.add(
        "grounding.google_search",
        "Grounding with Google Search queries",
        "grounding.google_search",
        turns * q(values, "grounding.share_of_turns")
        + q(values, "grounding.google_search_queries_per_month"),
        "queries",
        source_item="grounding.share_of_turns",
    )
    b.add(
        "grounding.enterprise_web",
        "Web Grounding for Enterprise queries",
        "grounding.enterprise_web",
        q(values, "grounding.enterprise_web_queries_per_month"),
        "queries",
    )
    b.add(
        "grounding.own_data",
        "Grounding with your own data (prompts)",
        "grounding.own_data",
        q(values, "grounding.own_data_prompts_per_month"),
        "prompts",
    )
    return b.lines()
