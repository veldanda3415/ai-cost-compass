import re
from importlib.resources import files
from typing import get_args

import pytest

from ai_cost_compass.model_tiers import TIERS
from ai_cost_compass.options import load_options, load_template, template_names
from ai_cost_compass.providers import UnknownProvider, get_provider
from ai_cost_compass.request import TemplateName

# docs/CONTRACT.md section 2, "Dropdowns per block (default first)"
CONTRACT_DROPDOWNS = {
    "ai_models": {
        "model": [
            "gemini-flash",
            "gemini-flash-lite",
            "gemini-pro",
            "claude-fable",
            "claude-opus",
            "claude-sonnet",
            "claude-haiku",
            "gpt",
            "grok",
            "muse",
            "llama",
            "llama-scout",
            "gpt-oss",
            "deepseek",
            "qwen",
            "glm",
            "kimi",
            "minimax",
            "gemma",
            "mistral",
            "codestral",
        ],
        "prompt_size": ["medium", "small", "large"],
        "answer_length": ["short", "medium", "long"],
        "caching": ["some", "none", "heavy"],
        "tier": ["standard", "flex_batch", "priority"],
    },
    "knowledge": {
        "retrieval": ["rag_engine", "none", "vector_search", "bigquery_vector", "agent_search"],
        "corpus_size": ["10gb", "1gb", "100gb", "1tb"],
        "refresh": ["monthly", "weekly", "daily"],
        "web_grounding": ["off", "some_turns", "every_turn"],
    },
    "data": {
        "bigquery_pricing": ["on_demand", "none", "standard_slots", "enterprise_slots"],
        "scanned_per_month": ["1tb", "100gb", "10tb", "100tb"],
        "stored": ["1tb", "100gb", "10tb", "100tb"],
        "loaded_per_day": ["none", "10gb", "100gb", "300gb", "1tb"],
        "dashboards": ["none", "looker_studio", "looker_studio_pro"],
    },
    "compute": {
        "runs_on": ["agent_engine", "cloud_run", "cloud_run_functions", "gke_autopilot"],
        "size": ["medium", "small", "large"],
        "always_on": ["scale_to_zero", "one_warm", "two_warm"],
        "seconds_per_turn": ["5", "2", "15"],
    },
    "network_ops": {
        "exposure": ["public_lb", "internal_only", "api_gateway"],
        "private_link": ["none", "ha_vpn", "interconnect"],
        "egress": ["low", "medium", "high"],
        "observability": ["basic", "standard", "heavy"],
    },
}

# docs/CONTRACT.md section 2, "Advanced items per block" (minimum set)
CONTRACT_ITEMS = {
    "ai_models": """model.role.router.share model.role.main.share model.role.reasoning.share
        model.input_tokens_per_turn model.output_tokens_per_turn model.thinking_tokens_per_turn
        model.cache_hit_share model.long_context_share model.endpoint model.batch_share
        model.cache_storage_token_hours""",
    "knowledge": """knowledge.embedding_model knowledge.embedding_tokens_per_gb knowledge.corpus_gb
        knowledge.chunks_stored knowledge.index_gb knowledge.retrievals_per_turn
        knowledge.query_tokens_per_retrieval knowledge.reembed_share_per_refresh
        knowledge.refreshes_per_month grounding.google_search_queries_per_month
        grounding.enterprise_web_queries_per_month grounding.own_data_prompts_per_month
        grounding.share_of_turns""",
    "data": """bigquery.scanned_tb_per_month bigquery.slots.baseline bigquery.slots.autoscale_max
        bigquery.slots.hours_per_month bigquery.storage.active_gb bigquery.storage.long_term_gb
        bigquery.storage.billing_model bigquery.streaming_gb gcs.standard_gb gcs.nearline_gb
        gcs.coldline_gb gcs.archive_gb looker_studio_pro.seats""",
    "compute": """compute.vcpu_per_instance compute.gib_per_instance compute.min_instances
        compute.max_instances compute.seconds_per_turn compute.cpu_always_allocated
        gke.vcpu_requested gke.gib_requested sessions.events_per_turn memory_bank.reads_per_turn
        memory_bank.writes_per_turn memory_bank.stored_gb compute.tool_services""",
    "network_ops": """network.lb.forwarding_rules network.lb.data_processed_gb
        network.armor.policies network.armor.rules network.armor.requests_millions
        network.vpn.tunnels network.vpn.hours_per_month network.vpn.data_gb
        network.interconnect.attachments network.interconnect.capacity_gbps
        network.interconnect.data_out_gb network.nat.gateways network.nat.data_gb
        network.dns.zones network.dns.queries_millions network.psc.endpoints network.psc.data_gb
        network.egress.intra_region_gb network.egress.inter_region_gb network.egress.internet_gb
        ops.logging_ingest_gb ops.trace_spans_millions ops.monitoring_metric_mib
        ops.model_armor_share_of_prompts""",
}

OPTIONS_TEXT = files("ai_cost_compass.providers.gcp").joinpath("options.yaml").read_text()


def test_options_load() -> None:
    options = load_options("gcp")
    assert options.provider == "gcp"
    assert set(options.blocks) == set(CONTRACT_DROPDOWNS)
    assert options.workload.template.default == "support_chatbot"
    assert options.workload.conversations_per_day.default == 1000
    assert options.workload.turns_per_conversation.default == 6
    assert options.constant("bytes_per_token") > 0


def test_unknown_provider() -> None:
    with pytest.raises(UnknownProvider, match="gcp"):
        get_provider("nope")


@pytest.mark.parametrize("block_id", sorted(CONTRACT_DROPDOWNS))
def test_block_dropdowns_match_contract(block_id: str) -> None:
    block = load_options("gcp").block(block_id)
    assert list(block.dropdowns) == list(CONTRACT_DROPDOWNS[block_id])
    for dropdown_id, expected in CONTRACT_DROPDOWNS[block_id].items():
        dropdown = block.dropdowns[dropdown_id]
        assert dropdown.allowed_values() == expected, dropdown_id
        if dropdown.values_from == "snapshot":
            assert dropdown.default == "google:medium"  # a tier, worked out from the snapshot
        else:
            assert dropdown.default == expected[0], dropdown_id


@pytest.mark.parametrize("block_id", sorted(CONTRACT_ITEMS))
def test_block_has_contract_advanced_items(block_id: str) -> None:
    ids = {spec.id for spec in load_options("gcp").block(block_id).advanced}
    missing = set(CONTRACT_ITEMS[block_id].split()) - ids
    assert not missing


def test_every_quantity_setting_has_cost_direction() -> None:
    for block in load_options("gcp").blocks.values():
        for dropdown in block.dropdowns.values():
            for value in dropdown.values.values():
                for setting in value.sets.values():
                    assert setting.cost_direction in ("up", "down")
        for spec in block.advanced:
            if spec.kind != "choice":
                assert spec.cost_direction in ("up", "down"), spec.id


def test_preset_settings_are_advanced_items_and_not_shared_between_dropdowns() -> None:
    for block_id, block in load_options("gcp").blocks.items():
        owner: dict[str, str] = {}
        ids = {spec.id for spec in block.advanced}
        for dropdown_id, dropdown in block.dropdowns.items():
            for value in dropdown.values.values():
                for item in value.sets:
                    assert item in ids, f"{block_id}: {item} is not an advanced item"
                    assert owner.setdefault(item, dropdown_id) == dropdown_id, item


def test_presets_are_tuned_and_their_basis_is_documented() -> None:
    setting_line = re.compile(r"^\s+[\w.]+: \{low: ")
    lines = [line for line in OPTIONS_TEXT.splitlines() if setting_line.match(line)]
    assert len(lines) > 50
    assert "TODO" not in OPTIONS_TEXT
    assert "# Basis for the presets" in OPTIONS_TEXT


def test_every_template_loads_and_names_existing_values() -> None:
    options = load_options("gcp")
    names = template_names("gcp")
    assert names == sorted(
        [
            "support_chatbot",
            "workflow_operator",
            "research_analyst",
            "multi_agent_orchestrator",
            "batch_extraction",
            "document_qa",
            "coding_assistant",
            "text_to_sql",
            "voice_agent",
            "content_generation",
        ]
    )
    # The request contract names the same templates, plus "custom" (no template).
    assert names == sorted(set(get_args(TemplateName)) - {"custom"})
    for name in names:
        template = load_template("gcp", name)
        assert template.name == name
        assert template.description
        assert set(template.blocks) == set(options.blocks), name
        for block_id, block_input in template.blocks.items():
            block = options.block(block_id)
            assert set(block_input.preset) == set(block.dropdowns), (name, block_id)
            for dropdown_id, value in block_input.preset.items():
                family, _, tier = value.partition(":")
                if tier:  # a model tier, such as google:medium
                    assert family in options.model_families and tier in TIERS, (name, value)
                    continue
                assert value in block.dropdowns[dropdown_id].allowed_values(), (name, value)
            for item in block_input.advanced:
                assert block.item(item.item) is not None, (name, item.item)


def test_batch_extraction_is_batch_heavy_with_one_turn() -> None:
    template = load_template("gcp", "batch_extraction")
    assert template.workload.turns_per_conversation.likely == 1
    ai = template.blocks["ai_models"]
    batch = next(item for item in ai.advanced if item.item == "model.batch_share")
    assert batch.quantity is not None and batch.quantity.likely >= 0.8
