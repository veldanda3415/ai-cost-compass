from decimal import Decimal

R = "us-central1"
BQ = f"gcp.bigquery.{R}"
NO_STORAGE = [{"item": "bigquery.storage.active_gb", "quantity": 0}]


def data(*advanced, **preset) -> dict:
    return {"blocks": {"data": {"preset": preset, "advanced": list(advanced)}}}


def test_on_demand_with_free_scan(run) -> None:
    r = run("data", data(*NO_STORAGE, {"item": "bigquery.scanned_tb_per_month", "quantity": 3}))
    [p] = r.priced()
    assert p.line.rate_id == f"{BQ}.on_demand_scan"
    assert p.free_tier_used == 1
    assert p.cost == Decimal(10)  # (3 - 1 free) TiB at 5


def test_on_demand_inside_free_scan(run) -> None:
    r = run("data", data(*NO_STORAGE, {"item": "bigquery.scanned_tb_per_month", "quantity": 0.5}))
    assert r.total() == 0


def slots(**kw):
    return [
        {"item": "bigquery.slots.baseline", "quantity": kw.get("baseline", 10)},
        {"item": "bigquery.slots.autoscale_max", "quantity": 100},
        {"item": "bigquery.slots.autoscale_avg_share", "quantity": 0.5},
        {"item": "bigquery.slots.hours_per_month", "quantity": 20},
    ]


def test_standard_slots_baseline_plus_autoscale(run) -> None:
    r = run("data", data(*NO_STORAGE, *slots(), bigquery_pricing="standard_slots"))
    # baseline 10 x 240 hours + 100 x 0.5 x 20 = 2,400 + 1,000 slot-hours at 1
    assert r.by_rate() == {f"{BQ}.slot_hour.standard": Decimal(3400)}
    assert all("on_demand_scan" not in rid for rid in r.rate_ids())


def test_enterprise_slots(run) -> None:
    r = run("data", data(*NO_STORAGE, *slots(), bigquery_pricing="enterprise_slots"))
    assert r.by_rate() == {f"{BQ}.slot_hour.enterprise": Decimal(6800)}


def test_none_has_no_bigquery_compute_lines(run) -> None:
    r = run("data", data(*NO_STORAGE, bigquery_pricing="none"))
    assert r.lines == []


def test_bigquery_vector_scans_are_not_in_the_data_block(run) -> None:
    r = run("data", {"blocks": {"knowledge": {"preset": {"retrieval": "bigquery_vector"}}}})
    assert all(line.block == "data" for line in r.lines)
    assert [line.item for line in r.lines if "on_demand_scan" in line.rate_id] == [
        "bigquery.on_demand_scan"
    ]


def storage(model: str):
    return [
        {"item": "bigquery.storage.active_gb", "quantity": 110},
        {"item": "bigquery.storage.long_term_gb", "quantity": 100},
        {"item": "bigquery.storage.billing_model", "attributes": {"value": model}},
    ]


def test_logical_storage_active_and_long_term(run) -> None:
    r = run("data", data(*storage("logical"), bigquery_pricing="none"))
    assert r.by_rate() == {
        f"{BQ}.storage.active.logical": Decimal(200),  # (110 - 10 free) x 2
        f"{BQ}.storage.long_term.logical": Decimal(100),
    }


def test_physical_storage(run) -> None:
    r = run("data", data(*storage("physical"), bigquery_pricing="none"))
    assert r.by_rate() == {
        f"{BQ}.storage.active.physical": Decimal(500),  # (110 - 10 free) x 5
        f"{BQ}.storage.long_term.physical": Decimal(200),
    }


def test_streaming_and_storage_write(run) -> None:
    r = run(
        "data",
        data(
            *NO_STORAGE,
            {"item": "bigquery.streaming_gb", "quantity": 4},
            {"item": "bigquery.storage_write_gb", "quantity": 4},
            bigquery_pricing="none",
        ),
    )
    assert r.by_rate() == {
        f"{BQ}.streaming_insert": Decimal(4),
        f"{BQ}.storage_write_api": Decimal(2),  # 2 GiB free
    }


def test_cloud_storage_classes(run) -> None:
    r = run(
        "data",
        data(
            *NO_STORAGE,
            {"item": "gcs.standard_gb", "quantity": 10},
            {"item": "gcs.nearline_gb", "quantity": 10},
            {"item": "gcs.coldline_gb", "quantity": 10},
            {"item": "gcs.archive_gb", "quantity": 10},
            bigquery_pricing="none",
        ),
    )
    assert r.by_rate() == {
        f"gcp.gcs.{R}.storage.standard": Decimal(25),  # (10 - 5 free) x 5
        f"gcp.gcs.{R}.storage.nearline": Decimal(20),
        f"gcp.gcs.{R}.storage.coldline": Decimal(10),
        f"gcp.gcs.{R}.storage.archive": Decimal(5),
    }


def test_looker_studio_has_no_line(run) -> None:
    r = run("data", data(*NO_STORAGE, bigquery_pricing="none", dashboards="looker_studio"))
    assert r.lines == []


def test_looker_studio_pro_seats(run) -> None:
    r = run(
        "data",
        data(
            *NO_STORAGE,
            {"item": "looker_studio_pro.seats", "quantity": 4},
            bigquery_pricing="none",
            dashboards="looker_studio_pro",
        ),
    )
    assert r.by_rate() == {"gcp.looker_studio_pro.seat": Decimal(40)}
