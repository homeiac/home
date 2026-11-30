"""Pinning, interval, cohort and freshness boundaries without media or services."""

import hashlib
import json
from pathlib import Path

import pytest

from .pipeline_metrics import live, load, render, render_live


def receipt() -> dict:
    return {
        "schema": "video.overlap.reconstructed.v1", "baseline": "2026-11-30T08:13:00+00:00", "observed": "2026-11-30T08:16:00+00:00",
        "source_transfer_wall_s": 17.494, "cold_slot_wall_s": 36.374,
        "transfer_and_cold_slot_wall_s": 7.758, "cold_checkpoint_slots": 5,
        "overlap_cpu_samples": None, "peak_overlapping_cold_slot_lifetimes": 1,
        "overlap_peak_slots_advancing_cpu_same_sample": None,
        "new_verified_nonreplay_whole": 4, "confirmed_new_feeder_whole": 3,
        "whole_index_delta": 4, "baseline_indexed": 106, "indexed": 110,
        "bad_ranges": 0, "remote_clock_mismatch": 0, "ambiguous_adoptions": 0,
    }


def pinned(tmp_path: Path, value: dict) -> dict:
    path = tmp_path / "snapshot.json"
    raw = json.dumps(value).encode()
    path.write_bytes(raw)
    return {"pipeline_observation": {"path": str(path), "sha256": hashlib.sha256(raw).hexdigest()}}


def test_cohort_split_not_all_adoptions_credited_to_feeder(tmp_path: Path) -> None:
    observation = load(pinned(tmp_path, receipt()))
    emitted = {}
    render(observation, lambda name, help_text, rows: emitted.update({name: rows}), {})
    assert dict((labels["origin"], value) for labels, value in emitted["pipeline_new_outputs"]) == {
        "concurrent_feeder": 3, "previously_buffered": 1,
    }
    assert "items" not in emitted  # Snapshot facts cannot increase native library coverage.
    assert emitted["pipeline_cpu_evidence_available"][0][1] == 0
    assert "pipeline_overlap_occupied_samples" not in emitted
    assert "pipeline_overlap_cpu_samples" not in emitted


@pytest.mark.parametrize("key,value", [
    ("transfer_and_cold_slot_wall_s", 18), ("remote_clock_mismatch", 1),
    ("ambiguous_adoptions", 1), ("whole_index_delta", 5),
    ("confirmed_new_feeder_whole", 5), ("cold_checkpoint_slots", True),
    ("overlap_peak_slots_advancing_cpu_same_sample", 0), ("overlap_cpu_samples", 0),
    ("baseline", "2026-11-30T08:13:00"), ("source_transfer_wall_s", float("nan")),
])
def test_invalid_proof_withholds_optional_facts(tmp_path: Path, key: str, value: object) -> None:
    source = receipt()
    source[key] = value
    observation = load(pinned(tmp_path, source))
    assert observation == {"reason": "invalid_receipt"}
    emitted = {}
    render(observation, lambda name, help_text, rows: emitted.update({name: rows}), {})
    assert set(emitted) == {"pipeline_observation_available"}
    assert emitted["pipeline_observation_available"][0][1] == 0


def test_tamper_and_missing_are_not_zero_overlap(tmp_path: Path) -> None:
    config = pinned(tmp_path, receipt())
    Path(config["pipeline_observation"]["path"]).write_text("{}")
    assert load(config)["reason"] == "invalid_receipt"
    assert load({}) == {"reason": "not_configured"}


def test_native_ready_zero_vs_stale_and_missing(tmp_path: Path) -> None:
    feeder = tmp_path / "feeder.json"
    feeder.write_text(json.dumps({"observed": 100, "phase": "reading_extent", "ready_sources": 0}))
    consumer = {"observed": 100, "phase": "input_wait", "active_workers": 0, "workers": []}
    config = {"pipeline_feeder_progress": str(feeder)}
    current = live(config, consumer, 110)
    assert current["feeder"]["count"] == current["consumer"]["count"] == 0
    assert current["consumer"]["state"] == "input_wait"
    emitted = {}
    render_live(live(config, consumer, 131), lambda name, help_text, rows: emitted.setdefault(name, []).extend(rows), {})
    assert "pipeline_current_items" not in emitted
    assert "pipeline_current_state" not in emitted
    assert len(emitted["pipeline_current_timestamp_seconds"]) == 2
    assert all(labels["reason"] == "stale" and value == 0
               for labels, value in emitted["pipeline_current_observation_available"])
    assert live({}, None, 110) == {"feeder": {"reason": "missing"}, "consumer": {"reason": "missing"}}


def test_closed_stop_is_a_phase_not_an_outage(tmp_path: Path) -> None:
    feeder = tmp_path / "feeder.json"
    feeder.write_text(json.dumps({"observed": 100, "phase": "stopped", "ready_sources": 2, "all_reaped": True}))
    current = live({"pipeline_feeder_progress": str(feeder)}, None, 101)
    assert current["feeder"]["state"] == "stopped"
    assert current["feeder"]["count"] == 2
    assert live({"pipeline_feeder_progress": str(feeder)}, None, 131)["feeder"]["reason"] == "stale"
    assert live({}, {"observed": 100, "phase": "closed", "active_workers": 1, "all_reaped": True}, 101)["consumer"]["reason"] == "invalid"


def test_local_occupancy_uses_observed_alive_not_unhandled_slots():
    p = {"observed": 100, "phase": "running", "active_workers": 2,
         "workers": [{"alive": False}, {"alive": True}]}
    assert live({}, p, 110)['consumer']['count'] == 1
    assert live({}, p, 131)['consumer']['reason'] == 'stale'
    p['workers'] = []
    assert live({}, p, 110)['consumer']['count'] == 0
    del p['workers']
    assert live({}, p, 110)['consumer']['reason'] == 'invalid'
    p['workers'] = [{'alive': 'false'}]
    assert live({}, p, 110)['consumer']['reason'] == 'invalid'
