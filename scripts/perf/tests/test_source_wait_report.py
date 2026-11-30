"""Offline receipt timing never equates summed worker cost with wall time."""

import json
import subprocess
import sys
from copy import deepcopy
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from source_wait_report import summarize

NS = 10**9


def envelope():
    return {"version": 1, "clock_id": "fixture-epoch", "window": {"start_ns": 0, "end_ns": 20 * NS}}


def interval(key, category, start, end):
    return {"id": key, "evidence_ref": "fixture/" + key, "category": category,
            "start_ns": None if start is None else start * NS,
            "end_ns": None if end is None else end * NS, "clock_id": "fixture-epoch"}


def test_nested_parallel_and_overlap_have_exact_union():
    data = envelope()
    data["intervals"] = [interval("stage", "composite_staging_setup", 0, 10),
                         interval("read", "active_transfer", 2, 8),
                         interval("worker1", "compute_readback", 5, 15),
                         interval("worker2", "compute_readback", 7, 18)]
    data["costs"] = [{"id": "cpu", "evidence_ref": "fixture/cpu", "category": "model",
                      "seconds": 100, "unit": "worker_seconds"}]
    result = summarize(data)
    assert result["observed_union_wall_seconds"] == 18
    assert result["unclassified_wall_seconds"] == 2
    assert result["category_union_wall_seconds"]["compute_readback"] == 13
    assert sum(x["wall_seconds"] for x in result["exclusive_category_sets"]) == 20
    assert result["duration_costs"][0]["seconds"] == 100
    assert result["eta"] is None
    assert result["category_union_wall_seconds"]["administrative_idle"] is None


def test_replay_is_idempotent_and_order_independent():
    data = envelope()
    rows = [interval("a", "active_transfer", 1, 5), interval("b", "compute_readback", 3, 7)]
    data["intervals"] = rows
    first = summarize(data)
    data["intervals"] = list(reversed(rows)) + deepcopy(rows)
    assert summarize(data) == first
    data["intervals"][-1]["end_ns"] += NS
    with pytest.raises(ValueError, match="conflicting"):
        summarize(data)


def test_unknown_bounds_not_filled_from_window_or_guard():
    data = envelope()
    data["intervals"] = [interval("open", "active_transfer", 2, None)]
    data["events"] = [{"id": "guard", "evidence_ref": "fixture/guard", "kind": "guard_stop",
                       "at_ns": 3 * NS, "clock_id": "fixture-epoch"}]
    result = summarize(data)
    assert result["unclassified_wall_seconds"] == 20
    assert result["category_union_wall_seconds"]["active_transfer"] is None
    assert result["category_union_wall_seconds"]["guard_hold"] is None
    assert result["unknown_interval_ids"] == ["open"]
    assert result["events"][0]["kind"] == "guard_stop"


def test_explicit_admin_evidence_and_window_clipping():
    data = envelope()
    data["intervals"] = [interval("prior", "compute_readback", 0, 5),
                         interval("renewal", "administrative_idle", 5, 17),
                         interval("next", "active_transfer", 17, 30)]
    result = summarize(data)
    assert result["observed_union_wall_seconds"] == 20
    assert result["category_union_wall_seconds"]["administrative_idle"] == 12
    assert result["category_union_wall_seconds"]["active_transfer"] == 3


@pytest.mark.parametrize("mutation", [
    lambda x: x.update(start_ns=5 * NS, end_ns=NS),
    lambda x: x.update(clock_id="remote-unmapped"),
    lambda x: x.update(start_ns=True),
    lambda x: x.update(end_ns=float("nan")),
    lambda x: x.update(category="invented"),
])
def test_clock_reset_unmapped_or_invalid_intervals_rejected(mutation):
    data = envelope()
    row = interval("a", "active_transfer", 1, 5)
    mutation(row)
    data["intervals"] = [row]
    with pytest.raises(ValueError):
        summarize(data)


def test_counter_reset_is_not_new_bytes_or_negative_transfer_rate():
    data = envelope()
    data["counters"] = [{"id": str(i), "evidence_ref": "fixture/counter", "stream": "bytes",
                         "at_ns": i * NS, "clock_id": "fixture-epoch", "value": value}
                        for i, value in enumerate([100, 200, 10, 40])]
    result = summarize(data)
    assert result["counter_resets"] == [{"stream": "bytes", "at_ns": 2 * NS}]
    assert result["eta"] is None
    assert result["observed_union_wall_seconds"] == 0


def video_run():
    return {"id": "run", "progress": {"started": 0, "ended": 16, "batches": [
        {"attempt": "batch", "started": 1, "ended": 15, "released": 16, "state": "adopted"}]},
        "receipts": {"batch": {"started": 8, "go": 9, "compute_ended": 12, "ended": 13}},
        "input_ledger": {"records": [{"asset": "synthetic", "started": 2, "ended": 7,
                                       "bytes": 200, "state": "staged"}]},
        "transfers": [{"id": "transfer", "receipt": {"start": 3, "end": 6, "header": {"seconds": 1.5}}}]}


def test_real_schema_adapter_does_not_relabel_composites_or_follow_paths():
    data = envelope()
    run = video_run()
    run["progress"]["batches"][0]["receipt"] = "/must/not/be/read/receipt.json"
    run["transfers"][0]["receipt"]["source"] = "/must/not/be/read/source.mov"
    data["video_runs"] = [run]
    result = summarize(data)
    categories = result["category_union_wall_seconds"]
    assert categories["composite_staging_setup"] == 7
    assert categories["source_helper_composite"] == 5
    assert categories["transfer_and_validation"] == 3
    assert categories["compute_readback"] == 5
    assert categories["adoption"] == 2
    assert categories["active_transfer"] is None
    assert categories["lock_wait"] is None
    assert result["observed_union_wall_seconds"] == 14
    assert result["duration_costs"] == [{"category": "paced_remote_stream", "seconds": 1.5,
                                         "unit": "unplaced_wall_seconds"}]
    assert any("lock_requested" in row for row in result["missing_instrumentation"])


def test_ledger_carryforward_dedup_and_failed_stage_is_not_transfer():
    data = envelope()
    first = video_run()
    second = {"id": "later", "input_ledger": deepcopy(first["input_ledger"]),
              "progress": {"batches": [{"attempt": "failed", "started": 17, "released": 18,
                                          "state": "staging"}]}}
    data["video_runs"] = [first, second]
    result = summarize(data)
    assert result["category_union_wall_seconds"]["source_helper_composite"] == 5
    assert result["category_union_wall_seconds"]["composite_staging_setup"] == 8
    assert "later/failed/compute" in result["unknown_interval_ids"]
    assert result["category_union_wall_seconds"]["guard_hold"] is None


def test_missing_receipt_computing_attempt_stays_unknown():
    data = envelope()
    run = video_run()
    run["receipts"] = {}
    run["progress"]["batches"][0]["state"] = "computing"
    data["video_runs"] = [run]
    result = summarize(data)
    assert result["category_union_wall_seconds"]["composite_staging_setup"] is None
    assert result["category_union_wall_seconds"]["compute_readback"] is None


def test_cost_replay_not_multiplied_and_nan_rejected():
    data = envelope()
    row = {"id": "cost", "evidence_ref": "fixture/cost", "category": "workers",
           "seconds": 99, "unit": "worker_seconds"}
    data["costs"] = [row, deepcopy(row)]
    assert summarize(data)["duration_costs"][0]["seconds"] == 99
    data["costs"] = [{**row, "seconds": float("nan")}]
    with pytest.raises(ValueError):
        summarize(data)


def test_cli_deterministic_and_failure_does_not_echo_payload(tmp_path):
    path = tmp_path / "receipt.json"
    path.write_text(json.dumps(envelope()))
    command = [sys.executable, str(Path(__file__).resolve().parents[1] / "source_wait_report.py"), str(path)]
    first = subprocess.check_output(command)
    assert subprocess.check_output(command) == first
    path.write_text('{"private":"never-echo"}')
    failure = subprocess.run(command, capture_output=True, text=True)
    assert failure.returncode == 2
    assert "never-echo" not in failure.stdout + failure.stderr


def test_conflicting_cumulative_ledger_snapshots_are_not_summed():
    data = envelope()
    first = video_run()
    second = {"id": "copy", "input_ledger": deepcopy(first["input_ledger"])}
    second["input_ledger"]["records"][0]["ended"] = 8
    data["video_runs"] = [first, second]
    with pytest.raises(ValueError, match="conflicting"):
        summarize(data)


def test_outside_and_zero_duration_observations_remain_distinct():
    data = envelope()
    data['window']['start_ns'] = 5 * NS
    data['intervals'] = [interval('before', 'active_transfer', 1, 2),
                         interval('after', 'active_transfer', 21, 22),
                         interval('instant', 'lock_wait', 8, 8)]
    data['events'] = [{'id': 'future', 'evidence_ref': 'fixture/event', 'kind': 'guard_stop',
                       'clock_id': 'fixture-epoch', 'at_ns': 21 * NS}]
    result = summarize(data)
    assert result['unclassified_wall_seconds'] == 15
    assert result['category_union_wall_seconds']['active_transfer'] is None
    assert result['category_union_wall_seconds']['lock_wait'] == 0
    assert result['events'] == []


def test_transfer_without_remote_duration_has_only_local_composite():
    data = envelope()
    run = video_run()
    run['transfers'][0]['receipt'].pop('header')
    data['video_runs'] = [run]
    result = summarize(data)
    assert result['duration_costs'] == []
    assert result['category_union_wall_seconds']['transfer_and_validation'] == 3
    assert result['category_union_wall_seconds']['active_transfer'] is None


def test_counter_same_timestamp_disagreement_is_rejected():
    data = envelope()
    data['counters'] = [{'id': str(i), 'evidence_ref': 'fixture/counter', 'stream': 'bytes',
                         'at_ns': NS, 'clock_id': 'fixture-epoch', 'value': value}
                        for i, value in enumerate([100, 200])]
    with pytest.raises(ValueError, match='conflicting counter'):
        summarize(data)
    data['counters'][1]['value'] = 100
    assert summarize(data)['counter_resets'] == []


@pytest.mark.parametrize('field,value', [
    ('version', True), ('clock_id', ''),
    ('window', {'start_ns': 0, 'end_ns': 0}),
    ('intervals', [None]),
    ('intervals', [{'id': 'missing-reference'}]),
    ('video_runs', [{'id': ''}]),
    ('video_runs', [{'id': 'run', 'progress': {'batches': [{}]}}]),
    ('video_runs', [{'id': 'run', 'transfers': [{'id': ''}]}]),
    ('events', [{'id': 'e', 'evidence_ref': 'fixture', 'clock_id': 'foreign', 'at_ns': 0}]),
    ('costs', [{'id': 'c', 'evidence_ref': 'fixture', 'category': 'worker',
                'seconds': 1, 'unit': 'invented_wall_unit'}]),
])
def test_bad_identity_scope_and_units_rejected(field, value):
    data = envelope()
    data[field] = value
    with pytest.raises(ValueError):
        summarize(data)


def test_inprocess_cli_success_and_module_entrypoint(tmp_path, monkeypatch, capsys):
    import runpy
    script = Path(__file__).resolve().parents[1] / 'source_wait_report.py'
    source = tmp_path / 'receipt.json'
    source.write_text(json.dumps(envelope()))
    monkeypatch.setattr(sys, 'argv', [str(script), str(source)])
    runpy.run_path(str(script), run_name='__main__')
    output = json.loads(capsys.readouterr().out)
    assert output['window_wall_seconds'] == 20
    assert output['unclassified_wall_seconds'] == 20


@pytest.mark.parametrize('contents', [None, '{invalid JSON private-value', '{"private":"never-echo"}'])
def test_cli_unreadable_and_malformed_inputs_have_sanitized_errors(tmp_path, monkeypatch, capsys, contents):
    from source_wait_report import main
    source = tmp_path / 'receipt.json'
    if contents is not None:
        source.write_text(contents)
    monkeypatch.setattr(sys, 'argv', ['source_wait_report.py', str(source)])
    with pytest.raises(SystemExit) as error:
        main()
    assert error.value.code == 2
    captured = capsys.readouterr()
    assert captured.out == ''
    assert captured.err == 'Source-wait report failed: invalid or unreadable receipt bundle.\n'
