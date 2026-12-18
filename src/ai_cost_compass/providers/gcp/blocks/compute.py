"""Compute and runtime block (docs/COST_MODEL.md section 3.4)."""

from __future__ import annotations

from decimal import Decimal

from ai_cost_compass.engine.price import BillableLine
from ai_cost_compass.pricing.store import RateStore
from ai_cost_compass.providers.gcp.blocks._common import LineBuilder, q
from ai_cost_compass.request import to_decimal
from ai_cost_compass.resolve import ResolvedRequest, hours_per_month, turns_per_month

BLOCK = "compute"
TOOL_PREFIX = "compute.tool_services."
SECONDS_PER_HOUR = Decimal(3600)
ONE = Decimal(1)


def _cloud_run(
    b: LineBuilder,
    prefix: str,
    label: str,
    *,
    turns: Decimal,
    seconds: Decimal,
    vcpu: Decimal,
    gib: Decimal,
    warm: Decimal,
    hours: Decimal,
    always_allocated: bool,
    source_item: str,
) -> None:
    busy_seconds = turns * seconds
    if always_allocated or warm > 0:
        # Instance-based billing: instances are billed for their whole lifetime.
        instance_seconds = max(warm * hours * SECONDS_PER_HOUR, busy_seconds)
        billing = "instance_based"
        cpu_seconds, mem_seconds = instance_seconds * vcpu, instance_seconds * gib
    else:
        billing = "request_based"
        cpu_seconds, mem_seconds = busy_seconds * vcpu, busy_seconds * gib
        b.add(
            f"{prefix}.requests",
            f"{label} requests",
            "cloud_run.requests",
            turns,
            "requests",
            source_item="workload.conversations_per_day",
        )
    b.add(
        f"{prefix}.vcpu",
        f"{label} vCPU-seconds ({billing.replace('_', '-')})",
        "cloud_run.vcpu",
        cpu_seconds,
        "vcpu_seconds",
        source_item=source_item,
        billing=billing,
    )
    b.add(
        f"{prefix}.memory",
        f"{label} GiB-seconds ({billing.replace('_', '-')})",
        "cloud_run.memory",
        mem_seconds,
        "gib_seconds",
        source_item=source_item,
        billing=billing,
    )


def build_lines(
    resolved: ResolvedRequest, values: dict[str, Decimal], snapshot: RateStore
) -> list[BillableLine]:
    b = LineBuilder(resolved, BLOCK)
    runs_on = resolved.presets[BLOCK]["runs_on"]
    turns = turns_per_month(values)
    hours = hours_per_month(values)
    vcpu = q(values, "compute.vcpu_per_instance")
    gib = q(values, "compute.gib_per_instance")
    warm = q(values, "compute.min_instances")
    seconds = q(values, "compute.seconds_per_turn")
    busy_hours = turns * seconds / SECONDS_PER_HOUR

    if runs_on == "agent_engine":
        # Idle time between turns is not billed when scaled to zero; warm instances run all month.
        b.add(
            "agent_engine.vcpu",
            "Agent Engine vCPU-hours",
            "agent_engine.vcpu",
            busy_hours * vcpu + warm * vcpu * hours,
            "vcpu_hours",
            source_item="compute.seconds_per_turn",
        )
        b.add(
            "agent_engine.memory",
            "Agent Engine GiB-hours",
            "agent_engine.memory",
            busy_hours * gib + warm * gib * hours,
            "gib_hours",
            source_item="compute.seconds_per_turn",
        )
    elif runs_on in ("cloud_run", "cloud_run_functions"):
        # Cloud Run functions bill as Cloud Run.
        _cloud_run(
            b,
            "cloud_run",
            "Cloud Run functions" if runs_on == "cloud_run_functions" else "Cloud Run",
            turns=turns,
            seconds=seconds,
            vcpu=vcpu,
            gib=gib,
            warm=warm,
            hours=hours,
            always_allocated=resolved.choices["compute.cpu_always_allocated"] == "true",
            source_item="compute.seconds_per_turn",
        )
    elif runs_on == "gke_autopilot":
        replica_hours = max(max(warm, ONE) * hours, busy_hours)
        b.add(
            "gke.vcpu",
            "GKE Autopilot pod vCPU-hours",
            "gke.vcpu",
            replica_hours * q(values, "gke.vcpu_requested"),
            "vcpu_hours",
            source_item="gke.vcpu_requested",
        )
        b.add(
            "gke.memory",
            "GKE Autopilot pod GiB-hours",
            "gke.memory",
            replica_hours * q(values, "gke.gib_requested"),
            "gib_hours",
            source_item="gke.gib_requested",
        )
        b.add(
            "gke.cluster_fee",
            "GKE cluster management fee",
            "gke.cluster_fee",
            hours,
            "cluster_hours",
            source="preset",
        )

    # Sessions and Memory Bank (the runs_on preset sets these to zero off Agent Engine).
    b.add(
        "sessions.events",
        "Agent Engine Sessions events",
        "sessions.events",
        turns * q(values, "sessions.events_per_turn"),
        "events",
        source_item="sessions.events_per_turn",
    )
    b.add(
        "memory_bank.reads",
        "Memory Bank retrievals",
        "memory_bank.reads",
        turns * q(values, "memory_bank.reads_per_turn"),
        "operations",
        source_item="memory_bank.reads_per_turn",
    )
    b.add(
        "memory_bank.writes",
        "Memory Bank writes",
        "memory_bank.writes",
        turns * q(values, "memory_bank.writes_per_turn"),
        "operations",
        source_item="memory_bank.writes_per_turn",
    )
    b.add(
        "memory_bank.storage",
        "Memory Bank storage",
        "memory_bank.storage",
        q(values, "memory_bank.stored_gb"),
        "GiB_month",
        source_item="memory_bank.stored_gb",
    )

    # Extra Cloud Run tool services, each priced like Cloud Run with its own size.
    for line in resolved.block_lines(BLOCK):
        if not line.item.startswith(TOOL_PREFIX):
            continue
        name = line.attributes.get("name", line.item.removeprefix(TOOL_PREFIX))
        _cloud_run(
            b,
            f"tool.{name}",
            f"Tool service {name} (Cloud Run)",
            turns=turns,
            seconds=values[line.item],
            vcpu=to_decimal(line.attributes["vcpu"]),
            gib=to_decimal(line.attributes["gib"]),
            warm=Decimal(0),
            hours=hours,
            always_allocated=False,
            source_item=line.item,
        )
    return b.lines()
