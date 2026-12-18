from decimal import Decimal

import pytest

from ai_cost_compass.providers.gcp.blocks.network_ops import pending_warnings

R = "us-central1"
N = f"gcp.network.{R}"

# advanced item -> rate id of the line it produces
ITEM_RATES = {
    "network.lb.forwarding_rules": f"{N}.lb_forwarding_rule_hour",
    "network.lb.data_processed_gb": f"{N}.lb_data_processed",
    "network.api_gateway.calls_per_turn": "gcp.api_gateway.calls",
    "network.armor.policies": "gcp.cloud_armor.policy_month",
    "network.armor.rules": "gcp.cloud_armor.rule_month",
    "network.armor.requests_millions": "gcp.cloud_armor.requests",
    "network.vpn.tunnels": f"{N}.vpn_tunnel_hour",
    "network.vpn.hours_per_month": f"{N}.vpn_tunnel_hour",
    "network.vpn.data_gb": f"{N}.vpn_egress",
    "network.interconnect.attachments": f"{N}.interconnect_attachment_hour",
    "network.interconnect.capacity_gbps": f"{N}.interconnect_attachment_hour",
    "network.interconnect.data_out_gb": f"{N}.interconnect_egress",
    "network.nat.gateways": f"{N}.nat_gateway_hour",
    "network.nat.data_gb": f"{N}.nat_data_processed",
    "network.dns.zones": "gcp.cloud_dns.zone_month",
    "network.dns.queries_millions": "gcp.cloud_dns.queries",
    "network.psc.endpoints": f"{N}.psc_endpoint_hour",
    "network.psc.data_gb": f"{N}.psc_data_processed",
    "network.egress.intra_region_gb": f"{N}.egress.intra_region",
    "network.egress.inter_region_gb": f"{N}.egress.inter_region",
    "network.egress.internet_gb": f"{N}.egress.internet",
    "ops.logging_ingest_gb": "gcp.cloud_logging.ingest",
    "ops.trace_spans_millions": "gcp.cloud_trace.spans",
    "ops.monitoring_metric_mib": "gcp.cloud_monitoring.metric_ingest",
    "ops.model_armor_share_of_prompts": "gcp.model_armor.tokens",
}
# Items that only produce a line together with a partner item
PARTNERS = {
    "network.vpn.hours_per_month": "network.vpn.tunnels",
    "network.interconnect.capacity_gbps": "network.interconnect.attachments",
}
QUIET_OPS = [
    {"item": "ops.logging_ingest_gb", "quantity": 0},
    {"item": "ops.trace_spans_millions", "quantity": 0},
    {"item": "ops.monitoring_metric_mib", "quantity": 0},
]


def net(*advanced, **preset) -> dict:
    return {"blocks": {"network_ops": {"preset": preset, "advanced": list(advanced)}}}


def test_contract_items_all_mapped() -> None:
    from ai_cost_compass.options import load_options

    ids = {s.id for s in load_options("gcp").block("network_ops").advanced}
    assert ids == set(ITEM_RATES)


@pytest.mark.parametrize("item", sorted(ITEM_RATES))
def test_every_advanced_item_produces_its_line(run, item: str) -> None:
    advanced = [{"item": item, "quantity": 0.5 if item.endswith("share_of_prompts") else 3}]
    if item in PARTNERS:
        advanced.append({"item": PARTNERS[item], "quantity": 1})
    r = run("network_ops", net(*advanced))
    assert ITEM_RATES[item] in r.rate_ids()
    assert all(line.quantity_source != "derived" for line in r.lines)


def test_defaults_add_derived_overhead_and_warning(run) -> None:
    r = run("network_ops")
    assert r.resolved.at_defaults["network_ops"]
    derived = {line.item: line for line in r.lines if line.quantity_source == "derived"}
    assert set(derived) == {"network.overhead.internet_egress", "network.overhead.lb_rule"}
    # 1,000 turns x 250 answer tokens x 4 bytes per token
    assert derived["network.overhead.internet_egress"].quantity == Decimal(1_000_000)
    assert derived["network.overhead.internet_egress"].origin == "derived"
    assert derived["network.overhead.lb_rule"].quantity == Decimal(240)
    # the preset's own LB and egress lines are replaced, not added on top
    assert not {"network.lb.forwarding_rules", "network.egress.internet_gb"} & {
        line.item for line in r.lines
    }
    [warning] = pending_warnings(r.resolved, r.store)
    assert warning.code == "estimated_network_overhead"


def test_advanced_item_removes_overhead(run) -> None:
    r = run("network_ops", net({"item": "network.dns.zones", "quantity": 1}))
    assert all(line.quantity_source != "derived" for line in r.lines)
    assert pending_warnings(r.resolved, r.store) == []


def test_non_default_dropdown_removes_overhead(run) -> None:
    r = run("network_ops", net(egress="medium"))
    assert all(line.quantity_source != "derived" for line in r.lines)
    assert f"{N}.egress.internet" in r.rate_ids()
    assert pending_warnings(r.resolved, r.store) == []


def test_logging_below_free_allowance_costs_zero(run) -> None:
    r = run("network_ops", net({"item": "ops.logging_ingest_gb", "quantity": 40}))
    [p] = [p for p in r.priced() if p.line.rate_id == "gcp.cloud_logging.ingest"]
    assert p.cost == 0 and p.free_tier_used == 40


def test_hour_based_items(run) -> None:
    r = run(
        "network_ops",
        net(
            *QUIET_OPS,
            {"item": "network.lb.forwarding_rules", "quantity": 2},
            {"item": "network.vpn.tunnels", "quantity": 2},
            {"item": "network.vpn.hours_per_month", "quantity": 100},
        ),
    )
    by_rate = r.by_rate()
    assert by_rate[f"{N}.lb_forwarding_rule_hour"] == Decimal(480)  # 2 rules x 240 hours
    assert by_rate[f"{N}.vpn_tunnel_hour"] == Decimal(200)


def test_model_armor_screens_prompt_and_answer_tokens(run) -> None:
    body = net(*QUIET_OPS, {"item": "ops.model_armor_share_of_prompts", "quantity": 1})
    body["blocks"]["ai_models"] = {
        "advanced": [
            {"item": "model.input_tokens_per_turn", "quantity": 5000},
            {"item": "model.output_tokens_per_turn", "quantity": 1000},
        ]
    }
    r = run("network_ops", body)
    [armor] = [p for p in r.priced() if p.line.rate_id == "gcp.model_armor.tokens"]
    assert armor.line.quantity == Decimal(6_000_000)
    assert armor.cost == Decimal(4)  # 6M - 2M free at 1 per 1M
