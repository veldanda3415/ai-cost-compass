from decimal import Decimal

R = "us-central1"
AE = f"gcp.agent_engine.{R}"
CR = f"gcp.cloud_run.{R}"

# medium size: 2 vCPU, 4 GiB; 1,000 turns a month x 360 busy seconds = 100 busy hours
BUSY = {"item": "compute.seconds_per_turn", "quantity": 360}
NO_SESSIONS = [
    {"item": "sessions.events_per_turn", "quantity": 0},
    {"item": "memory_bank.reads_per_turn", "quantity": 0},
    {"item": "memory_bank.writes_per_turn", "quantity": 0},
    {"item": "memory_bank.stored_gb", "quantity": 0},
]


def compute(*advanced, workload=None, **preset) -> dict:
    body = {"blocks": {"compute": {"preset": preset, "advanced": list(advanced)}}}
    if workload:
        body["workload"] = workload
    return body


def test_agent_engine_scale_to_zero_with_free_hours(run) -> None:
    r = run("compute", compute(BUSY, *NO_SESSIONS, runs_on="agent_engine"))
    assert r.by_rate() == {
        f"{AE}.vcpu_hour": Decimal(150),  # 200 vCPU-hours - 50 free
        f"{AE}.gib_hour": Decimal(300),  # 400 GiB-hours - 100 free
    }


def test_agent_engine_warm_instance_runs_all_month(run) -> None:
    r = run("compute", compute(BUSY, *NO_SESSIONS, runs_on="agent_engine", always_on="one_warm"))
    # + 1 instance x 240 hours x (2 vCPU, 4 GiB)
    assert r.by_rate() == {f"{AE}.vcpu_hour": Decimal(630), f"{AE}.gib_hour": Decimal(1260)}


def test_free_hours_applied_once_per_run(run) -> None:
    low = run("compute", compute(BUSY, *NO_SESSIONS, runs_on="agent_engine"), "low")
    high = run("compute", compute(BUSY, *NO_SESSIONS, runs_on="agent_engine"), "high")
    assert low.total() == high.total() == Decimal(450)


def test_sessions_and_memory_bank(run) -> None:
    r = run(
        "compute",
        compute(
            {"item": "sessions.events_per_turn", "quantity": 2},
            {"item": "memory_bank.reads_per_turn", "quantity": 1},
            {"item": "memory_bank.writes_per_turn", "quantity": 0.5},
            {"item": "memory_bank.stored_gb", "quantity": 3},
            runs_on="agent_engine",
        ),
    )
    by_rate = r.by_rate()
    assert by_rate[f"{AE}.session_event"] == Decimal(2)
    assert by_rate[f"{AE}.memory_retrieval"] == Decimal(1)
    assert by_rate[f"{AE}.memory_write"] == Decimal(1)
    assert by_rate[f"{AE}.memory_storage"] == Decimal(3)


def test_cloud_run_presets_have_no_sessions(run) -> None:
    r = run("compute", compute(BUSY, runs_on="cloud_run"))
    assert not any("agent_engine" in rid for rid in r.rate_ids())


def test_cloud_run_request_based(run) -> None:
    r = run("compute", compute(BUSY, runs_on="cloud_run"))
    assert r.by_rate() == {
        f"{CR}.requests": Decimal(0),  # 1,000 requests, inside the free 2M
        f"{CR}.vcpu_second.request_based": Decimal(150),  # (720,000 - 180,000) / 3,600
        f"{CR}.gib_second.request_based": Decimal(300),  # (1,440,000 - 360,000) / 3,600
    }


def test_cloud_run_cpu_always_allocated(run) -> None:
    always = {"item": "compute.cpu_always_allocated", "attributes": {"value": "true"}}
    r = run("compute", compute(BUSY, always, runs_on="cloud_run"))
    assert r.by_rate() == {
        f"{CR}.vcpu_second.instance_based": Decimal(200),
        f"{CR}.gib_second.instance_based": Decimal(400),
    }


def test_cloud_run_warm_instance_is_instance_based(run) -> None:
    r = run("compute", compute(BUSY, runs_on="cloud_run", always_on="one_warm"))
    # 1 instance x 240 hours = 864,000 seconds > 360,000 busy seconds
    assert r.by_rate() == {
        f"{CR}.vcpu_second.instance_based": Decimal(480),
        f"{CR}.gib_second.instance_based": Decimal(960),
    }


def test_cloud_run_functions_bill_as_cloud_run(run) -> None:
    functions = run("compute", compute(BUSY, runs_on="cloud_run_functions"))
    cloud_run = run("compute", compute(BUSY, runs_on="cloud_run"))
    assert functions.by_rate() == cloud_run.by_rate()


def test_gke_autopilot_with_cluster_fee(run) -> None:
    month = {"conversations_per_day": 100, "turns_per_conversation": 1, "days_per_month": 30}
    r = run("compute", compute(BUSY, runs_on="gke_autopilot", workload=month))
    # one replica all month: 720 hours x (2 vCPU, 4 GiB); fee 720 - 500 free hours
    assert r.by_rate() == {
        f"gcp.gke_autopilot.{R}.vcpu_hour": Decimal(1440),
        f"gcp.gke_autopilot.{R}.gib_hour": Decimal(2880),
        "gcp.gke.cluster_management_hour": Decimal(220),
    }


def test_extra_tool_service(run) -> None:
    tool = {
        "item": "compute.tool_services",
        "quantity": 720,
        "attributes": {"name": "search", "vcpu": "1", "gib": "0.5"},
    }
    r = run("compute", compute(BUSY, *NO_SESSIONS, tool, runs_on="agent_engine"))
    by_rate = r.by_rate()
    # 1,000 turns x 720 s x 1 vCPU = 720,000 vCPU-s, minus 180,000 free
    assert by_rate[f"{CR}.vcpu_second.request_based"] == Decimal(150)
    # 360,000 GiB-s, all inside the free 360,000
    assert by_rate[f"{CR}.gib_second.request_based"] == 0
    assert {line.item for line in r.lines if line.item.startswith("tool.")} == {
        "tool.search.requests",
        "tool.search.vcpu",
        "tool.search.memory",
    }
