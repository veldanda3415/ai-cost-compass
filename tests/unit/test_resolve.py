from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from ai_cost_compass.request import EstimateRequest
from ai_cost_compass.resolve import (
    CONVERSATIONS_PER_DAY,
    UnknownItem,
    UnknownOption,
    resolve,
)

EXAMPLE = Path(__file__).parents[2] / "examples" / "support_chatbot.json"
TODAY = date(2026, 12, 17)


def example() -> EstimateRequest:
    return EstimateRequest.model_validate_json(EXAMPLE.read_text())


def req(**blocks: dict) -> EstimateRequest:
    return EstimateRequest.model_validate({"workload": {}, "blocks": blocks})


def test_example_resolves() -> None:
    resolved = resolve(example(), today=TODAY)
    assert resolved.provider == "gcp"
    assert resolved.region == "us-central1"
    assert resolved.as_of == date(2026, 12, 17)
    assert resolved.presets["network_ops"]["private_link"] == "ha_vpn"
    assert resolved.line(CONVERSATIONS_PER_DAY).likely == 2000
    # 2000 conversations x 6 turns x 30 days
    assert resolved.workload.turns_per_month.likely == Decimal(360000)
    assert resolved.workload.hours_per_month.likely == Decimal(720)
    thinking = resolved.line("model.thinking_tokens_per_turn")
    assert (thinking.low, thinking.likely, thinking.high) == (0, 500, 1500)
    assert resolved.line("network.vpn.tunnels").likely == 2
    assert resolved.extras[0].catalog_service == "Pub/Sub"
    assert resolved.choices["model.endpoint"] == "global"


def test_every_line_has_a_source() -> None:
    resolved = resolve(example(), today=TODAY)
    assert resolved.lines
    for line in resolved.lines:
        assert line.source in ("template", "preset", "user")
    assert resolved.line("model.thinking_tokens_per_turn").source == "user"
    assert resolved.line("model.input_tokens_per_turn").source == "preset"
    assert resolved.line("knowledge.query_tokens_per_retrieval").source == "template"


def test_advanced_beats_preset() -> None:
    resolved = resolve(
        req(
            ai_models={
                "preset": {"prompt_size": "large"},
                "advanced": [{"item": "model.input_tokens_per_turn", "quantity": 777}],
            }
        ),
        today=TODAY,
    )
    line = resolved.line("model.input_tokens_per_turn")
    assert (line.low, line.likely, line.high, line.source) == (777, 777, 777, "user")


def test_request_preset_beats_template() -> None:
    # research_analyst's template picks the high-tier Google model and vector_search
    base = EstimateRequest.model_validate({"workload": {"template": "research_analyst"}})
    resolved = resolve(base, today=TODAY)
    assert resolved.presets["ai_models"]["model"] == "google:high"
    assert resolved.presets["knowledge"]["retrieval"] == "vector_search"

    override = EstimateRequest.model_validate(
        {
            "workload": {"template": "research_analyst"},
            "blocks": {"knowledge": {"preset": {"retrieval": "none"}}},
        }
    )
    resolved = resolve(override, today=TODAY)
    assert resolved.presets["knowledge"]["retrieval"] == "none"
    assert resolved.presets["ai_models"]["model"] == "google:high"
    assert resolved.line("knowledge.retrievals_per_turn").likely == 0


def test_template_beats_options_default() -> None:
    resolved = resolve(
        EstimateRequest.model_validate({"workload": {"template": "workflow_operator"}}),
        today=TODAY,
    )
    assert resolved.presets["compute"]["runs_on"] == "cloud_run"
    assert resolved.line("workload.turns_per_conversation").likely == 12


def test_custom_template_uses_option_defaults() -> None:
    resolved = resolve(
        EstimateRequest.model_validate({"workload": {"template": "custom"}}), today=TODAY
    )
    assert resolved.region == "us-central1"
    assert resolved.line(CONVERSATIONS_PER_DAY).likely == 1000
    assert resolved.presets["compute"]["runs_on"] == "agent_engine"
    assert resolved.at_defaults["network_ops"] is True


def test_unknown_value_lists_allowed_values() -> None:
    with pytest.raises(UnknownOption) as err:
        resolve(req(knowledge={"preset": {"retrieval": "pinecone"}}), today=TODAY)
    message = str(err.value)
    assert "pinecone" in message
    for allowed in ("rag_engine", "none", "vector_search", "bigquery_vector", "agent_search"):
        assert allowed in message


def test_unknown_dropdown_lists_allowed_dropdowns() -> None:
    with pytest.raises(UnknownOption, match="allowed dropdowns: retrieval, corpus_size"):
        resolve(req(knowledge={"preset": {"backend": "none"}}), today=TODAY)


def test_unknown_item_suggests_close_match() -> None:
    with pytest.raises(UnknownItem, match="did you mean model.cache_hit_share"):
        resolve(
            req(ai_models={"advanced": [{"item": "model.cache_hit_shar", "quantity": 0.5}]}),
            today=TODAY,
        )


def test_item_in_wrong_block_is_named() -> None:
    with pytest.raises(UnknownItem, match="belongs to block 'data'"):
        resolve(
            req(ai_models={"advanced": [{"item": "gcs.standard_gb", "quantity": 1}]}),
            today=TODAY,
        )


def endpoint(value: str) -> dict:
    return {"advanced": [{"item": "model.endpoint", "attributes": {"value": value}}]}


def test_choice_item_validates_value() -> None:
    resolved = resolve(
        req(
            ai_models={
                "advanced": [{"item": "model.endpoint", "attributes": {"value": "regional"}}]
            }
        ),
        today=TODAY,
    )
    assert resolved.choices["model.endpoint"] == "regional"
    with pytest.raises(UnknownOption, match="allowed values: global, regional"):
        resolve(
            req(
                ai_models={"advanced": [{"item": "model.endpoint", "attributes": {"value": "eu"}}]}
            ),
            today=TODAY,
        )


def test_list_items_are_kept_separately() -> None:
    resolved = resolve(
        req(
            compute={
                "advanced": [
                    {
                        "item": "compute.tool_services",
                        "quantity": 1,
                        "attributes": {"name": "search", "vcpu": "1", "gib": "0.5"},
                    },
                    {
                        "item": "compute.tool_services",
                        "quantity": 2,
                        "attributes": {"name": "crm", "vcpu": "1", "gib": "1"},
                    },
                ]
            }
        ),
        today=TODAY,
    )
    assert resolved.line("compute.tool_services.search").likely == 1
    assert resolved.line("compute.tool_services.crm").attributes["gib"] == "1"


def test_unit_conversion_on_advanced_item() -> None:
    resolved = resolve(
        req(data={"advanced": [{"item": "gcs.standard_gb", "quantity": 1, "unit": "TiB"}]}),
        today=TODAY,
    )
    assert resolved.line("gcs.standard_gb").likely == Decimal(1024)


def test_out_of_bounds_is_a_pending_warning() -> None:
    resolved = resolve(
        req(ai_models={"advanced": [{"item": "model.cache_hit_share", "quantity": 1.5}]}),
        today=TODAY,
    )
    codes = [(w.code, w.items) for w in resolved.pending_warnings]
    assert ("quantity_out_of_bounds", ["model.cache_hit_share"]) in codes


def test_cost_direction_picks_run_values() -> None:
    resolved = resolve(example(), today=TODAY)
    cache = resolved.line("model.cache_hit_share")
    assert cache.cost_direction == "down"
    assert resolved.values("low")["model.cache_hit_share"] == cache.high
    assert resolved.values("high")["model.cache_hit_share"] == cache.low


def test_resolving_twice_is_identical() -> None:
    first = resolve(example(), today=TODAY)
    second = resolve(example(), today=TODAY)
    assert first == second
    assert first.echo() == second.echo()


def test_echo_is_a_valid_request() -> None:
    echo = resolve(example(), today=TODAY).echo()
    again = EstimateRequest.model_validate(echo["request"])
    assert again.blocks.compute.preset["runs_on"] == "agent_engine"
    assert len(again.blocks.compute.preset) == 4
