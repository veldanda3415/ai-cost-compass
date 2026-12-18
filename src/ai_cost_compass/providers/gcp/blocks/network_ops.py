"""Networking and operations block (docs/COST_MODEL.md section 3.5)."""

from __future__ import annotations

from decimal import Decimal

from ai_cost_compass.engine.price import BillableLine
from ai_cost_compass.options import load_options
from ai_cost_compass.pricing.store import RateStore
from ai_cost_compass.providers.gcp.blocks._common import LineBuilder, q
from ai_cost_compass.resolve import (
    PendingWarning,
    ResolvedRequest,
    hours_per_month,
    turns_per_month,
)

BLOCK = "network_ops"

# Lines replaced by the estimated overhead when the block is left at its defaults.
OVERHEAD_REPLACES = {
    "network.lb.forwarding_rules",
    "network.lb.data_processed_gb",
    "network.egress.internet_gb",
    "network.egress.inter_region_gb",
    "network.egress.intra_region_gb",
}

# item -> (billable, label, unit, multiplier) for items priced straight from their value.
# multiplier: None, "hours" (x hours per month) or "turns" (x turns per month).
SIMPLE: list[tuple[str, str, str, str, str | None]] = [
    (
        "network.lb.forwarding_rules",
        "network.lb.rule",
        "Load balancer forwarding rules",
        "rule_hours",
        "hours",
    ),
    (
        "network.lb.data_processed_gb",
        "network.lb.data",
        "Load balancer data processed",
        "GiB",
        None,
    ),
    (
        "network.api_gateway.calls_per_turn",
        "network.api_gateway.calls",
        "API Gateway calls",
        "calls",
        "turns",
    ),
    ("network.armor.policies", "network.armor.policy", "Cloud Armor policies", "policies", None),
    ("network.armor.rules", "network.armor.rule", "Cloud Armor rules", "rules", None),
    (
        "network.armor.requests_millions",
        "network.armor.requests",
        "Cloud Armor requests",
        "million_requests",
        None,
    ),
    ("network.vpn.data_gb", "network.vpn.data", "HA VPN data out", "GiB", None),
    (
        "network.interconnect.data_out_gb",
        "network.interconnect.data",
        "Interconnect data out",
        "GiB",
        None,
    ),
    (
        "network.nat.gateways",
        "network.nat.gateway",
        "Cloud NAT gateway-hours",
        "gateway_hours",
        "hours",
    ),
    ("network.nat.data_gb", "network.nat.data", "Cloud NAT data processed", "GiB", None),
    ("network.dns.zones", "network.dns.zone", "Cloud DNS managed zones", "zones", None),
    (
        "network.dns.queries_millions",
        "network.dns.queries",
        "Cloud DNS queries",
        "million_queries",
        None,
    ),
    (
        "network.psc.endpoints",
        "network.psc.endpoint",
        "Private Service Connect endpoint-hours",
        "endpoint_hours",
        "hours",
    ),
    (
        "network.psc.data_gb",
        "network.psc.data",
        "Private Service Connect data processed",
        "GiB",
        None,
    ),
    (
        "network.egress.intra_region_gb",
        "network.egress.intra_region",
        "Egress within the region",
        "GiB",
        None,
    ),
    (
        "network.egress.inter_region_gb",
        "network.egress.inter_region",
        "Egress between regions",
        "GiB",
        None,
    ),
    (
        "network.egress.internet_gb",
        "network.egress.internet",
        "Egress to the internet",
        "GiB",
        None,
    ),
    ("ops.logging_ingest_gb", "ops.logging", "Cloud Logging ingestion", "GiB", None),
    ("ops.trace_spans_millions", "ops.trace", "Cloud Trace spans", "million_spans", None),
    ("ops.monitoring_metric_mib", "ops.monitoring", "Cloud Monitoring metric data", "MiB", None),
]


def overhead_applies(resolved: ResolvedRequest) -> bool:
    return resolved.at_defaults[BLOCK]


def build_lines(
    resolved: ResolvedRequest, values: dict[str, Decimal], snapshot: RateStore
) -> list[BillableLine]:
    b = LineBuilder(resolved, BLOCK)
    turns = turns_per_month(values)
    hours = hours_per_month(values)
    overhead = overhead_applies(resolved)

    for item, billable, label, unit, multiplier in SIMPLE:
        if overhead and item in OVERHEAD_REPLACES:
            continue
        quantity = q(values, item)
        if multiplier == "hours":
            quantity *= hours
        elif multiplier == "turns":
            quantity *= turns
        b.add(item, label, billable, quantity, unit)

    b.add(
        "network.vpn.tunnels",
        "HA VPN tunnel-hours",
        "network.vpn.tunnel",
        q(values, "network.vpn.tunnels") * q(values, "network.vpn.hours_per_month"),
        "tunnel_hours",
    )
    b.add(
        "network.interconnect.attachments",
        "Interconnect attachment-hours (per Gbps)",
        "network.interconnect.attachment",
        q(values, "network.interconnect.attachments")
        * q(values, "network.interconnect.capacity_gbps")
        * hours,
        "gbps_hours",
    )
    tokens_per_turn = (
        q(values, "model.input_tokens_per_turn")
        + q(values, "model.output_tokens_per_turn")
        + q(values, "model.thinking_tokens_per_turn")
    )
    b.add(
        "ops.model_armor",
        "Model Armor tokens screened",
        "ops.model_armor",
        turns * q(values, "ops.model_armor_share_of_prompts") * tokens_per_turn,
        "tokens",
        source_item="ops.model_armor_share_of_prompts",
    )

    if overhead:
        bytes_per_token = load_options(resolved.provider).constant("bytes_per_token")
        answer_tokens = q(values, "model.output_tokens_per_turn")
        b.add(
            "network.overhead.internet_egress",
            "Estimated internet egress for answers",
            "network.egress.internet",
            turns * answer_tokens * bytes_per_token,
            "bytes",
            source="derived",
            origin="derived",
        )
        b.add(
            "network.overhead.lb_rule",
            "Estimated load balancer forwarding rule",
            "network.lb.rule",
            hours,
            "rule_hours",
            source="derived",
            origin="derived",
        )
    return b.lines()


def pending_warnings(resolved: ResolvedRequest, snapshot: RateStore) -> list[PendingWarning]:
    if not overhead_applies(resolved):
        return []
    return [
        PendingWarning(
            code="estimated_network_overhead",
            message=(
                "Networking was left at its defaults, so an estimated overhead (internet egress "
                "for answers and one load balancer rule) was added. It is an estimate, not a "
                "measurement; set the networking block to replace it."
            ),
            items=["network.overhead.internet_egress", "network.overhead.lb_rule"],
        )
    ]
