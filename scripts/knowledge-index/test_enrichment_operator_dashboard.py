"""Independently enumerate workloads and exercise generated operator/telemetry contracts."""

from dataclasses import replace
import json
from pathlib import Path
import runpy
import pytest

import enrichment_operator_dashboard as operator
from enrichment_overview import EMPTY, workloads, other_workloads


@pytest.fixture
def works():
    return workloads() + other_workloads()


@pytest.fixture
def table(works):
    panel = runpy.run_path(str(Path(__file__).with_name("gen-dashboard.py")))["_panel"]
    return operator.operator_table(panel, works, y=34)


@pytest.mark.parametrize("source", ["resource", "observer"])
def test_newly_registered_workload_must_have_a_mapping(works, tmp_path, source):
    resources = json.loads((operator.REGISTRY / "shared-workloads.json").read_text())
    observers = json.loads(
        (operator.REGISTRY / "shared-workload-observers.json").read_text()
    )
    if source == "resource":
        resources["mac-m5/metal"]["workloads"].append("new-video-output-producer")
    else:
        observers["workloads"]["new-video-output-producer"] = {"state": "active"}
    (tmp_path / "shared-workloads.json").write_text(json.dumps(resources))
    (tmp_path / "shared-workload-observers.json").write_text(json.dumps(observers))
    with pytest.raises(ValueError, match="new-video-output-producer"):
        operator._all(works, tmp_path)


def test_dashboard_only_workload_without_mapping_also_fails(works):
    with pytest.raises(ValueError, match="new-joint-tracker"):
        operator.executive_targets(
            [*works, replace(works[0], key="new-joint-tracker")], cumulative=False
        )


def test_registered_id_needs_a_real_bound_operator_and_owner(works, monkeypatch):
    monkeypatch.setitem(operator.REGISTRY_KEYS, "cricket-indexer", "misspelled-cricket")
    with pytest.raises(ValueError, match="misspelled-cricket"):
        operator._all(works)
    monkeypatch.undo()
    monkeypatch.delitem(operator.OWNERS, "semantic")
    with pytest.raises(ValueError, match="semantic"):
        operator._all(works)


@pytest.mark.parametrize("cumulative", [False, True])
def test_charts_cover_actual_shared_registry_and_entire_dashboard(works, cumulative):
    # This inventory is loaded from the resources + worker observer configuration;
    # it is independent of the chart's authored series/workload list.
    expected = {w.key for w in works} | {
        operator.REGISTRY_KEYS[k] for k in operator.registered_ids()
    }
    expected.add("semantic")
    pairs = operator.executive_targets(works, cumulative=cumulative)
    chart = {legend.split(" · ", 1)[0] for _, legend in pairs}
    assert chart == {operator.OPERATORS[k].title for k in expected}
    assert len(chart) == 19
    assert len(set(legend for _, legend in pairs)) == len(pairs)
    for expr, legend in pairs:
        assert expr.strip()
        assert legend.endswith("/min") == (not cumulative)
    for key in ("semantic", "immich", "frigate", "planner", "age"):
        assert all(
            expr == EMPTY
            for expr, legend in pairs
            if legend.startswith(operator.OPERATORS[key].title + " · ")
        )


def test_useful_outputs_keep_provenance_and_native_units(works):
    pairs = operator.executive_targets(works, cumulative=False)

    def outputs(key):
        return [
            (expr, legend)
            for expr, legend in pairs
            if legend.startswith(operator.OPERATORS[key].title + " · ")
        ]

    ((video, vlabel),) = outputs("video")
    assert all(
        word in video
        for word in ["household_library", "completed_by_backend", "changes(", "resets("]
    )
    assert (
        "cached_partition_trial" not in video
        and "active_workers" not in video
        and "reused" not in video
    )
    assert "{{backend}}" in vlabel and vlabel.endswith("videos/min")
    ((remote, rlabel),) = [(q, l) for q, l in outputs("geometry") if "{{backend}}" in l]
    assert (
        "remote_cold_unique_sources_per_second" in remote and "compatibility" in remote
    )
    assert "{{instance}}" not in rlabel and remote.endswith(" * 60")
    ((linked, label),) = outputs("participants")
    assert (
        'knowledge_index_participant_mentions{state="linked"}' in linked
        and "photos_scanned" not in linked
    )
    assert "linked mentions/min" in label
    assert 'stage="library-ocr-tags",state="reused"' in outputs("ocr")[0][0]
    assert "knowledge_index_audio_jobs" in outputs("audio")[0][0]
    assert "finished_total" not in outputs("audio")[0][0]
    assert "incremental_batches" in outputs("downstream")[0][0]
    assert (
        "batches/min" in outputs("downstream")[0][1]
        and outputs("semantic")[0][0] == EMPTY
    )


def test_known_owners_and_service_bindings_survive_missing_observations(table):
    inventory = table["targets"][:3]
    assert max(len(t["expr"].encode()) for t in inventory) < 5000
    for target in inventory:
        for key in (
            "geometry",
            "video",
            "actions",
            "semantic",
            "audio",
            "ocr",
            "immich",
        ):
            assert (
                '"workload","' + operator.OPERATORS[key].title + '"' in target["expr"]
            )
    assert '"owner","Household video extraction"' in inventory[0]["expr"]
    assert '"owner","Downstream action backfill"' in inventory[0]["expr"]
    assert "household-video-consumer" in inventory[1]["expr"]
    assert "photo-geometry-fleet" in inventory[1]["expr"]
    assert "private-photo-action-consumer" in inventory[1]["expr"]
    assert "3 Mac + 3 RTX" in inventory[1]["expr"]
    assert all(
        t["range"] is False and t["instant"] and t["format"] == "table"
        for t in table["targets"]
    )
    outer, fields, organize = table["transformations"]
    assert outer["options"] == {"byField": "workload", "mode": "outerTabular"}
    names = organize["options"]["renameByName"]
    assert list(names.values())[:4] == [
        "Workload",
        "Accountable owner",
        "State",
        "Node / backend",
    ]
    assert (
        set(fields["options"]["include"]["names"]) == set(names) and "Time" not in names
    )
    assert {
        "Useful rate",
        "Rate unit",
        "Remaining",
        "Occupancy unit",
        "Report age (s)",
    } <= set(names.values())
    assert table["fieldConfig"]["defaults"]["noValue"] == "Unknown"
    assert "Unobserved" in str(table["fieldConfig"]["overrides"])


def test_lifecycle_preserves_zero_missing_stale_and_closed_cases(works):
    mapped = operator._all(works)

    def native(key):
        stamp, left, worker, _ = operator._provider(mapped, key)
        return worker, operator._state(key, stamp, left, worker)

    worker, video = native("video")
    assert all(
        x in worker
        for x in (
            'component="consumer"',
            'kind="active_consumer_workers"',
            'reason="fresh"',
            "- 30",
            "- 90",
        )
    )
    assert (
        'state="input_wait"' in video
        and "blocked_source" not in video
        and "cached_partition_trial" not in video
    )
    geometry_worker, geo = native("geometry")
    assert (
        "worker_heartbeat" in geometry_worker
        and "fleet_unique_eligible_source_versions" not in geometry_worker
    )
    disposition = geo.split(" or on() ")[0]
    assert all(
        k in disposition
        for k in (
            "fleet_unique_eligible_source_versions",
            "count by(job,instance)",
            "remote_verification_errors",
            "queue_status_unknown",
            "pending|running",
            "*0+14",
        )
    )
    assert "worker_heartbeat_timestamp_seconds" not in disposition
    assert (
        "verified_throughput_measured" in native("semantic")[1]
        and "sgn(" not in native("semantic")[1]
    )
    assert (
        "+ 8" in video
    )  # Stale has an explicit code; no source observation remains null.
    assert "vector(0)" not in worker and "floor" not in worker
    assert "backend_running" in native("actions")[0]
    for key in ("reuse", "planner", "age", "downstream"):
        assert "sgn(" not in native(key)[1] and "+ 10" in native(key)[1]
