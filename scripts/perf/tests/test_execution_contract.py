"""Executable regressions for management promises that previously failed in practice."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import subprocess
import sys

import pytest

PERF = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PERF))
from execution_contract import check_execution


def save(path, payload):
    content = json.dumps(payload).encode()
    path.write_bytes(content)
    return {"path": str(path), "sha256": hashlib.sha256(content).hexdigest()}


@pytest.fixture
def case(tmp_path):
    artifacts = [{"kind": kind, **save(tmp_path / kind, {"synthetic": kind})}
                 for kind in ("runtime", "launcher", "session")]
    floor = {"id": "peer", "workers": 3, "duty_percent": 100}
    member = {"id": "producer", "run_id": "run-a", "owner": "implementation",
              "resource_owner": "resources", "requested_workers": 10,
              "max_observation_age_ns": 30,
              "window": {"start_ns": 1, "renewal_review_ns": 150,
                         "latest_dispatch_ns": 180, "hard_end_ns": 200},
              "artifacts": artifacts, "protected_floors": [floor]}
    receipt = {"member_id": "producer", "run_id": "run-a", "observed_ns": 100, "state": "running",
               "process_observed_ns": 100, "queue_observed_ns": 100, "floors_observed_ns": 100,
               "dispatched_ns": 90, "artifact_sha256": {a["kind"]: a["sha256"] for a in artifacts},
               "policy": {"memory_pressure": "warning", "swap": "warning"},
               "active_workers": 9, "launched_workers": 10, "ready_backlog": 100,
               "queue": {"total": 102, "states": {"running": 10, "pending": 90, "complete": 2}},
               "protected_floors": [deepcopy(floor)]}
    return {"version": 1, "members": [member]}, receipt, tmp_path


def inspect(case, at=110, running=False):
    contract, receipt, root = case
    observations = {"members": [{"id": "producer", **save(root / "receipt", receipt)}]}
    return check_execution(contract, observations, at, running)


def control(action, basis, observed=100):
    return {"member_id": "producer", "run_id": "run-a", "observed_ns": observed,
            "action": action, "basis": basis, "owner": "resources"}


def test_running_and_pressure_warnings_pass(case):
    case[1]["memory_pressure"] = 2
    case[1]["swap_growth"] = 100
    assert inspect(case, running=True)["status"] == "pass"


@pytest.mark.parametrize("field,value,code", [
    ("observed_ns", 0, "stale_or_future"),
    ("observed_ns", 111, "stale_or_future"),
    ("run_id", "old-run", "wrong_run"),
    ("active_workers", 0, "not_actually_running"),
    ("active_workers", None, "not_actually_running"),
    ("active_workers", True, "invalid_active"),
    ("state", "staging", "not_actually_running"),
    ("state", "closed", "closed_without"),
    ("launched_workers", 11, "invalid_launched"),
    ("stop_reason", "memory_pressure", "pressure_only_stop"),
    ("stop_reason", "swap", "pressure_only_stop"),
    ("policy", {"memory_pressure": "stop", "swap": "warning"}, "pressure_only_stop_policy"),
])
def test_contradictory_execution_fails(case, field, value, code):
    case[1][field] = value
    with pytest.raises(ValueError, match=code):
        inspect(case, running=True)


def test_no_silent_downshift_but_evidenced_input_shortfall(case):
    case[1].update(launched_workers=6, active_workers=4)
    with pytest.raises(ValueError, match="silent_concurrency"):
        inspect(case)
    case[1]["adjustment"] = {"reason": "input_unavailable", "evidence": save(case[2] / "shortfall", control("input_unavailable", "input_unavailable"))}
    assert inspect(case)["status"] == "pass"


def test_expiry_and_renewal_are_enforced(case):
    case[1].update({key: 201 for key in ("observed_ns", "process_observed_ns", "queue_observed_ns", "floors_observed_ns")})
    with pytest.raises(ValueError, match="active_outside_window"):
        inspect(case, 201)
    case[1].update({key: 160 for key in ("observed_ns", "process_observed_ns", "queue_observed_ns", "floors_observed_ns")})
    with pytest.raises(ValueError, match="renewal_decision_overdue"):
        inspect(case, 160)
    case[1]["continuation"] = {"action": "hold", "owner": "resources",
                              "evidence": save(case[2] / "decision", control("hold", "named_peer", 155))}
    assert inspect(case, 160)["status"] == "pass"


def test_configured_floor_not_busy_count_and_queue_claims_remain(case):
    case[1]["active_workers"] = None
    assert inspect(case)["status"] == "pass"  # Unknown process state does not delete SQL running=10.
    case[1]["protected_floors"][0]["workers"] = 0
    with pytest.raises(ValueError, match="protected_floor"):
        inspect(case)
    case[1]["protected_floors"][0].update(workers=3, duty_percent=50)
    with pytest.raises(ValueError, match="protected_floor"):
        inspect(case)


def test_missing_swarm_member_and_artifact_tampering_fail(case):
    contract, receipt, root = case
    observations = {"members": [{"id": "producer", **save(root / "receipt", receipt)}]}
    contract["members"].append({**contract["members"][0], "id": "child"})
    with pytest.raises(ValueError, match="missing_or_extra_member"):
        check_execution(contract, observations, 110)
    contract["members"].pop()
    (root / "launcher").write_text("changed")
    with pytest.raises(ValueError, match="artifact_digest_mismatch"):
        check_execution(contract, observations, 110)


def test_queue_scope_and_session_preflight_fail(case):
    case[1]["queue"]["states"].pop("running")
    with pytest.raises(ValueError, match="queue_scope_mismatch"):
        inspect(case)
    case[0]["members"][0]["artifacts"].pop()
    with pytest.raises(ValueError, match="missing_preflight_artifacts"):
        inspect(case)


def test_cli_nonzero_for_stopped_work_and_json_for_running(case):
    contract, receipt, root = case
    save(root / "contract.json", contract)
    def run():
        save(root / "observations.json", {"members": [{"id": "producer", **save(root / "receipt", receipt)}]})
        return subprocess.run([sys.executable, str(PERF / "workload.py"), "check-execution",
                               "--contract", str(root / "contract.json"), "--observations",
                               str(root / "observations.json"), "--at-ns", "110", "--require-running"],
                              capture_output=True, text=True)
    assert json.loads(run().stdout)["status"] == "pass"
    receipt.update(state="closed", active_workers=0)
    failed = run()
    assert failed.returncode == 2 and "not_actually_running" in failed.stderr


@pytest.mark.parametrize("field,value,code", [
    ("member_id", "other", "wrong_run_receipt"),
    ("artifact_sha256", {}, "execution_artifact_binding"),
    ("process_observed_ns", 1, "process_observation"),
    ("queue_observed_ns", 1, "queue_observed"),
    ("floors_observed_ns", 1, "floors_observed"),
    ("dispatched_ns", 181, "dispatch_outside"),
])
def test_review_provenance_and_independent_clock_regressions(case, field, value, code):
    case[1][field] = value
    with pytest.raises(ValueError, match=code):
        inspect(case)


@pytest.mark.parametrize("field,value,code", [
    ("member_id", "other", "wrong_decision_identity"),
    ("run_id", "old", "wrong_decision_identity"),
    ("observed_ns", 0, "wrong_decision_time"),
    ("action", "other", "wrong_decision_action"),
    ("basis", "memory_pressure", "unsupported_decision_basis"),
])
def test_old_or_pressure_relabelled_adjustments_fail(case, field, value, code):
    case[1].update(launched_workers=6, active_workers=4)
    record = control("measured_stepdown", "protected_outcome")
    record[field] = value
    case[1]["adjustment"] = {"reason": "measured_stepdown", "evidence": save(case[2] / "decision", record)}
    with pytest.raises(ValueError, match=code):
        inspect(case)


def test_same_receipt_cannot_certify_two_swarm_members(case):
    contract, receipt, root = case
    contract["members"].append({**deepcopy(contract["members"][0]), "id": "child"})
    reference = save(root / "receipt", receipt)
    with pytest.raises(ValueError, match="wrong_run_receipt"):
        check_execution(contract, {"members": [{"id": m, **reference} for m in ("producer", "child")]}, 110)


def test_staging_is_consistent_but_not_running(case):
    case[1].update(state="staging", launched_workers=0, active_workers=0)
    assert inspect(case)["status"] == "pass"
    with pytest.raises(ValueError, match="not_actually_running"):
        inspect(case, running=True)


def test_evidenced_protected_outcome_stepdown(case):
    case[1].update(launched_workers=6, active_workers=4)
    case[1]["adjustment"] = {"reason": "measured_stepdown", "evidence": save(
        case[2] / "decision", control("measured_stepdown", "protected_outcome"))}
    assert inspect(case)["status"] == "pass"
