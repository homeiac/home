"""Independently enumerate workloads and exercise generated operator/telemetry contracts."""

from dataclasses import replace
import json
import os
import subprocess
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
    assert len(chart) == len(expected)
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
        for word in ["household_video_accepted_outputs_per_second", "pumped-piglet", "window_seconds=\"900\"", "household_video_queue_available"]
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


def test_known_owners_and_service_bindings_survive_missing_observations(table, works):
    (target,) = table["targets"]
    assert (
        target["instant"] and not target["range"] and target["format"] == "time_series"
    )
    query = target["expr"]
    for key in ("geometry", "video", "actions", "semantic", "audio", "ocr", "immich"):
        assert query.count('"workload","' + operator.OPERATORS[key].title + '"') == 1
    for service in (
        "household-video-chunks",
        "photo-geometry-fleet",
        "private-photo-action-consumer",
    ):
        assert service in query
    assert "Owned chunk claims (not processes)" in query
    assert "Piglet GPU + remote CPU + optional Mac" in query
    assert "3 Mac + 3 RTX" in query
    assert (
        '"owner","Household video extraction"' in query
        and '"owner","Downstream action backfill"' in query
    )
    # Native Grafana instant results have a Time and a Value field per series, with
    # labels in Value.labels. Joining those frames on a nonexistent field loses readings.
    labels, merge, numbers, fields, organize = table["transformations"]
    assert labels == {"id": "labelsToFields", "options": {"mode": "columns"}}
    assert merge["id"] == "merge"
    numeric = {c["targetField"] for c in numbers["options"]["conversions"]}
    assert numeric == {"state", "rate", "remaining", "occupancy", "age"}
    for measurement in numeric:
        expected = {w.key for w in works} | {operator.REGISTRY_KEYS[k] for k in operator.registered_ids()} | {'semantic'}
        assert query.count(f"group_left({measurement})") == len(expected)
        assert f'count_values("{measurement}",' in query
        sentinel = "Unobserved" if measurement == "state" else "Unknown"
        assert f'"{measurement}","{sentinel}"' in query
    for override in table["fieldConfig"]["overrides"]:
        if override["matcher"]["options"] == "Workload":
            assert override["properties"][0]["value"] >= 210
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
    assert all(x in worker for x in ("household_video_active_chunk_claims", "pumped-piglet", "queue_available", "- 90"))
    assert 'input_wait' not in video and 'pipeline_current' not in video
    assert '+ 17' in video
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


def test_grafana_12_frontend_on_native_instant_frames(table):
    """Replay the actual native Time + Value.labels schema through the deployed frontend.

    Set GRAFANA_TEST_NODE_MODULES to the node_modules directory of a disposable
    npm install of @grafana/data@12.0.1. No cluster or credentials are used.
    """
    modules = os.environ.get("GRAFANA_TEST_NODE_MODULES")
    if not modules:
        pytest.skip(
            "Grafana engine test requires the pinned Grafana 12.0.1 npm package"
        )
    # The native API places dimensions on Value.labels even for instant queries.
    # Synthetic counts exercise the same observed labels and missing-value cases.
    frames = []
    for key, state, rate, left, workers in (
        ("geometry", "14", "0", "0", "Unknown"),
        ("actions", "3", "0.9138933568622338", "2653", "6"),
        ("semantic", "13", "Unknown", "Unknown", "Unknown"),
    ):
        op = operator.OPERATORS[key]
        labels = {
            "workload": op.title,
            "state": state,
            "rate": rate,
            "remaining": left,
            "occupancy": workers,
            "age": "10",
            "owner": operator.OWNERS[key],
            "executor": op.executor,
            "rate_unit": op.unit + "/min",
            "remaining_unit": op.unit,
            "worker_unit": "Workers",
            "service": op.service,
            "floor": op.floor,
            "evidence": op.evidence,
        }
        frames.append(
            {
                "refId": "A",
                "length": 1,
                "fields": [
                    {"name": "Time", "type": "time", "values": [100000], "config": {}},
                    {
                        "name": "Value",
                        "type": "number",
                        "values": [1],
                        "labels": labels,
                        "config": {"displayNameFromDS": "Workload inventory"},
                    },
                ],
            }
        )
    verify = """
const assert = require('node:assert/strict');
const fs = require('node:fs');
global.window = { location: {origin:'http://localhost'}, addEventListener() {} };
const g = require('@grafana/data');
assert.equal(require('@grafana/data/package.json').version, '12.0.1');
const {lastValueFrom} = require('rxjs');
const {panel, frames} = JSON.parse(fs.readFileSync(0,'utf8'));
const transforms = new Map(Object.values(g.standardTransformers).map(t=>[t.id,t]));
for (const t of transforms.values()) g.standardTransformersRegistry.register({id:t.id,transformation:t});
(async()=>{
 const result = await lastValueFrom(g.transformDataFrame(panel.transformations,frames));
 assert.equal(result.length,1);
 const table=result[0];
 assert.equal(table.length,3); assert.equal(table.fields.length,14);
 const flat={};
 for(const field of table.fields){
   const name=g.getFieldDisplayName(field,table,result);
   assert.ok(!flat[name]); flat[name]=field;
   field.config={...field.config, ...panel.fieldConfig.defaults};
   for(const override of panel.fieldConfig.overrides) if(override.matcher.options===name)
     for(const p of override.properties) field.config[p.id]=p.value;
 }
 const expected = {
   'Photo body joints':['Fleet scope covered','0.00',0,null],
   'Group action linking':['Processing claimed jobs','0.91',2653,6],
   'Semantic action publication':['Output measurement unavailable','Unknown',null,null],
 };
 for(const [i,w] of flat.Workload.values.entries()){
   const formatted=(name)=>g.getDisplayProcessor({field:flat[name],theme:g.createTheme()})(flat[name].values[i]).text;
   assert.deepEqual([formatted('State'),formatted('Useful rate'),flat.Remaining.values[i],
                     flat['Observed occupancy'].values[i]], expected[w]); delete expected[w];
 }
 assert.equal(Object.keys(expected).length,0);
})().catch(e=>{console.error(e);process.exitCode=1});
"""
    subprocess.run(
        ["node", "-e", verify],
        input=json.dumps({"panel": table, "frames": frames}),
        text=True,
        check=True,
        env={**os.environ, "NODE_PATH": modules},
        timeout=30,
    )


def test_household_and_executive_share_original_acceptance_rate_not_reattribution():
    works = workloads() + other_workloads()
    household = next(w for w in works if w.key == 'video')
    executive = next(q for q, label in operator.executive_targets(works, cumulative=False)
                     if label.startswith(operator.OPERATORS['video'].title + ' · '))
    assert household.rates in executive
    assert 'household_video_accepted_outputs_per_second' in executive and 'household_video_queue_available' in executive
    assert 'pumped-piglet' in executive and 'window_seconds="900"' in executive
    assert 'deriv(' not in executive and 'completed_by_backend' not in executive
    assert 'max by(backend)' in executive and 'time() - 90' in executive
