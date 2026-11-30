"""Legacy resource receipts cannot take down queue/ETA accounting."""

import json
from pathlib import Path

import pytest

from .report import observation_config, optional_constraints, render_timing
from .source_policy_metrics import load as policy_load


def source(tmp_path: Path) -> tuple[dict, Path, Path]:
    ledger = tmp_path / "ledger.json"
    state = tmp_path / "legacy.json"
    ledger.write_text(json.dumps({"charged_bytes": 30, "reserved_bytes": 2, "cap": 20, "hard_end": 100}))
    state.write_text(json.dumps({"ledger": str(ledger), "hard_end": 100, "cap": 20,
        "latest_dispatch": 90, "review_at": 80, "observed": 70,
        "administrative_idle_seconds": 0, "source_rate_limit": 2}))
    return {"constraint_state": str(state)}, ledger, state


def test_lifetime_growth_does_not_enforce_historical_cap(tmp_path: Path) -> None:
    config, _, _ = source(tmp_path)
    value, status = optional_constraints(config)
    assert status == "historical_snapshot"
    assert value["source_budget"] == {"charged": 30, "reserved": 2, "cap": 20}


@pytest.mark.parametrize("failure", ("missing", "bad_json", "changed_horizon", "nan", "boolean_bytes"))
def test_bad_legacy_limits_do_not_withhold_conditional_eta(tmp_path: Path, failure: str) -> None:
    config, ledger, state = source(tmp_path)
    if failure == "missing":
        state.unlink()
    elif failure == "bad_json":
        state.write_text("not json")
    elif failure == "changed_horizon":
        value = json.loads(ledger.read_text()); value["hard_end"] = 101; ledger.write_text(json.dumps(value))
    elif failure == "nan":
        value = json.loads(state.read_text()); value["observed"] = float("nan"); state.write_text(json.dumps(value))
    else:
        value = json.loads(ledger.read_text()); value["charged_bytes"] = True; ledger.write_text(json.dumps(value))
    value, status = optional_constraints(config)
    assert value is None and status == "invalid_legacy_receipt"
    emitted = {}
    render_timing({"constraint_measurement": value, "constraint_status": status,
        "strata": {"remaining": {"short_bounded": 20}, "excluded": {}, "asof": 400},
        "cycle_measurement": {"start": 100, "end": 300, "cycles": 1,
            "phases": {"staging_setup": 50, "compute_readback": 40, "adoption": 10, "end_to_end": 100},
            "outputs": {"new": 7, "withheld": 2, "failed": 1, "reused": 0}}},
        lambda name, help_text, rows: emitted.update({name: rows}), {})
    assert emitted["eligible_remaining"][0][1] == 20
    assert len(emitted["conditional_seconds_remaining"]) == 2
    assert "source_budget_bytes" not in emitted
    assert emitted["constraint_observation_available"][0][1] == 0


def test_observation_overlay_cannot_replace_native_queue_or_generation(tmp_path: Path) -> None:
    overlay = tmp_path / "bindings.json"
    native = {"queue": "native.sqlite3", "household_progress": "current-generation.json"}
    overlay.write_text(json.dumps({"household_progress": "old-generation.json"}))
    result = observation_config(native, overlay)
    assert result["household_progress"] == native["household_progress"]
    assert result["queue"] == native["queue"]
    assert policy_load(result)["reason"] == "constraint_unavailable"
    overlay.write_text(json.dumps({"pipeline_feeder_progress": "feeder.json"}))
    result = observation_config(native, overlay)
    assert result["pipeline_feeder_progress"] == "feeder.json"
    assert result["household_progress"] == "current-generation.json"
    assert native == {"queue": "native.sqlite3", "household_progress": "current-generation.json"}
