"""Fabricated intake events only; no queue mutation, jobs or native services."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import subprocess
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from autonomous_intake import check_autonomous_intake


def save(path, value):
    data = json.dumps(value).encode(); path.write_bytes(data)
    return {"path": str(path), "sha256": hashlib.sha256(data).hexdigest()}


@pytest.fixture
def case(tmp_path):
    policy = {"mode": "continuous", "agent_assignment_required": False, "poll_interval_ns": 20,
              "worker_slots": 2, "budgets": {"read": {"unit": "bytes", "limit": 100}},
              "protected_outcomes": {"reader": {"metric": "latency", "unit": "ms", "maximum": 20}}, "max_intake_delay_ns": 50, "retry_max_attempts": 3, "retry_max_elapsed_ns": 30}
    artifacts = [{"kind": k, **save(tmp_path / k, {"intake": policy} if k == "config" else {"fixture": k})}
                 for k in ("source", "config", "dispatcher")]
    contract = {"version": 1, "scope": "ongoing_production", "workload_id": "workload", "service_id": "service",
                "host_id": "host", "deployment_id": "deployment", "dispatcher_id": "dispatcher", "queue_id": "queue", "source_id": "inventory",
                "max_observation_age_ns": 10, "max_qualification_age_ns": 100, "artifacts": artifacts}
    bound = {k: contract[k] for k in ("workload_id", "host_id", "deployment_id", "service_id", "dispatcher_id", "queue_id", "source_id")}
    bound["artifact_sha256"] = {a["kind"]: a["sha256"] for a in artifacts}
    def event(time, **values):
        return {**deepcopy(bound), "observed_ns": time, "instance_id": "native-1", **values}
    proof = event(80,
        before=event(10, management_session_id="agent-1", management_session_present=True, preloaded_job_ids=["a", "b"]),
        disconnect=event(20, management_session_id="agent-1", state="absent"),
        opportunity=event(30, released_job_ids=["a"], active_job_ids=["b"], available_slots=1),
        discovery=event(40, job_id="c", source_version="source-v1", origin="native_inventory", eligible=True, assigned=False),
        claim=event(50, job_id="c", source_version="source-v1", origin="native_queue", assignment_actor="dispatcher"),
        commit=event(60, job_id="c", source_version="source-v1", output_sha256="a"*64, durability="committed"),
        management_absent=event(70, management_session_id="agent-1", state="continuously_absent", start_ns=20))
    current = event(100, eligible_job_ids=["d"], active_job_ids=["e"], state="active", intake_state="polling", oldest_unclaimed_eligible_ns=90, free_slot_since_ns=90, queue_observed_ns=100, service_observed_ns=100)
    active = event(99, origin="native_queue", job_ids=["e"])
    wait = event(99, owner="native_dispatcher", affected_job_ids=["d"], next_check_ns=110, action="polling")
    measurement = event(98, affected_job_ids=["d"], budget_id="read", unit="bytes", used=100, native_status=403)
    return {"measurement": measurement, "contract": contract, "proof": proof, "current": current, "active": active, "wait": wait,
            "policy": policy, "root": tmp_path}


def prepare(case):
    case["wait"]["measurement"] = save(case["root"] / "measurement", case["measurement"])
    case["current"]["active_claims"] = save(case["root"] / "active", case["active"])
    case["current"]["continuation"] = save(case["root"] / "wait", case["wait"])
    return {"current": save(case["root"] / "current", case["current"]),
            "qualification": save(case["root"] / "proof", case["proof"])}


def check(case, at=105):
    return check_autonomous_intake(case["contract"], prepare(case), at)


def update_policy(case):
    artifact = next(a for a in case["contract"]["artifacts"] if a["kind"] == "config")
    artifact.update(save(case["root"] / "config", {"intake": case["policy"]}))
    for record in (case["proof"], case["current"], case["active"], case["wait"], case["measurement"],
                   *(case["proof"][k] for k in ("before", "disconnect", "opportunity", "discovery", "claim", "commit", "management_absent"))):
        record["artifact_sha256"]["config"] = artifact["sha256"]


def test_rolling_refill_while_preloaded_work_remains_active(case):
    result = check(case)
    assert result["status"] == "pass" and result["qualified_job_id"] == "c"
    assert case["proof"]["opportunity"]["active_job_ids"] == ["b"]
    case["proof"]["opportunity"].update(released_job_ids=[], active_job_ids=[], available_slots=2)
    assert check(case)["status"] == "pass"


def test_preloaded_only_and_alive_agent_wait_counterexample(case):
    case["proof"]["discovery"]["job_id"] = "b"
    with pytest.raises(ValueError, match="not_new_native_eligible_job"): check(case)
    case["proof"]["discovery"]["job_id"] = "c"
    case["current"].update(eligible_job_ids=[str(i) for i in range(100)], active_job_ids=[], state="awaiting_agent_next_assignment")
    with pytest.raises(ValueError, match="agent_wait_or_unknown_state"): check(case)
    case["current"]["state"] = "idle"
    with pytest.raises(ValueError, match="idle_with_eligible_backlog"): check(case)


@pytest.mark.parametrize("section,key,value,code", [
    ("contract", "version", True, "invalid_contract"), ("contract", "scope", "diagnostic", "invalid_contract"),
    ("contract", "max_observation_age_ns", 0, "invalid_freshness"),
    ("contract", "artifacts", [], "missing_artifacts"),
    ("proof", "source_id", "other", "wrong_event_binding"),
    ("proof", "observed_ns", 106, "stale_or_future_event"),
    ("current", "instance_id", "", "invalid_current_instance_or_time"),
    ("current", "observed_ns", 70, "stale_or_future_event"),
    ("current", "eligible_job_ids", "d", "invalid_job_ids"),
    ("current", "eligible_job_ids", ["d", "d"], "duplicate_job_ids"),
    ("current", "state", "polling", "state_activity_mismatch"),
    ("active", "job_ids", [], "unbound_current_claims"),
    ("active", "observed_ns", 80, "stale_or_future_event"),
])
def test_bad_top_level(case, section, key, value, code):
    case[section][key] = value
    with pytest.raises(ValueError, match=code): check(case)

@pytest.mark.parametrize("section,key,value,code", [
    ("before", "preloaded_job_ids", {}, "invalid_job_ids"),
    ("before", "management_session_present", False, "missing_management_disconnect"),
    ("disconnect", "management_session_id", "different", "missing_management_disconnect"),
    ("opportunity", "available_slots", 0, "no_native_intake_opportunity"),
    ("opportunity", "released_job_ids", ["unknown"], "no_native_intake_opportunity"),
    ("opportunity", "instance_id", "other", "wrong_native_instance"),
    ("discovery", "assigned", True, "not_new_native_eligible_job"),
    ("discovery", "origin", "agent", "not_new_native_eligible_job"),
    ("discovery", "source_id", "other", "wrong_event_binding"),
    ("claim", "queue_id", "other", "wrong_event_binding"),
    ("claim", "source_version", "changed", "wrong_claim_lineage"),
    ("claim", "assignment_actor", "agent", "wrong_claim_lineage"),
    ("claim", "observed_ns", 35, "intake_event_order"),
    ("commit", "output_sha256", "wrong", "missing_durable_output"),
    ("commit", "durability", "pending", "missing_durable_output"),
])
def test_bad_qualification(case, section, key, value, code):
    case["proof"][section][key] = value
    with pytest.raises(ValueError, match=code): check(case)


def test_discovered_job_cannot_already_be_active(case):
    case["proof"]["opportunity"]["active_job_ids"] = ["c"]
    with pytest.raises(ValueError, match="not_new_native_eligible_job"): check(case)


def test_unchanged_historical_qualification_survives_native_restart(case):
    case["current"].update(observed_ns=1000, instance_id="native-2", oldest_unclaimed_eligible_ns=990, free_slot_since_ns=990, queue_observed_ns=1000, service_observed_ns=1000)
    case["active"].update(observed_ns=999, instance_id="native-2")
    case["wait"].update(observed_ns=999, instance_id="native-2", next_check_ns=1010)
    assert check(case, at=1005)["status"] == "pass"
    case["active"]["observed_ns"] = 99
    with pytest.raises(ValueError, match="stale_or_future_event"): check(case, at=1005)


def test_partial_occupancy_cannot_hide_stall_and_full_capacity_can_work(case):
    case["current"]["oldest_unclaimed_eligible_ns"] = 1
    case["current"]["free_slot_since_ns"] = 1
    with pytest.raises(ValueError, match="eligible_backlog_stalled"): check(case)
    case["current"]["active_job_ids"] = ["e", "f"]
    case["active"]["job_ids"] = ["e", "f"]
    assert check(case)["status"] == "pass"
    case["current"]["active_job_ids"].append("g")
    with pytest.raises(ValueError, match="invalid_current_capacity"): check(case)


def test_empty_queue_still_has_native_poll(case):
    case["current"].update(eligible_job_ids=[], active_job_ids=[], state="idle")
    case["wait"]["affected_job_ids"] = []
    assert check(case)["status"] == "pass"
    case["wait"]["next_check_ns"] = 104
    with pytest.raises(ValueError, match="unbounded_or_missed_native_poll"): check(case)
    case["wait"]["next_check_ns"] = 10000
    with pytest.raises(ValueError, match="unbounded_or_missed_native_poll"): check(case)


def test_current_no_work_and_native_wait_identity(case):
    case["current"]["active_job_ids"] = []
    with pytest.raises(ValueError, match="active_without_work"): check(case)
    case["current"]["state"] = "polling"
    assert check(case)["status"] == "pass"
    case["wait"]["owner"] = "codex"
    with pytest.raises(ValueError, match="unbound_continuation"): check(case)
    case["wait"]["owner"] = "native_dispatcher"
    case["wait"]["action"] = "awaiting_agent"
    with pytest.raises(ValueError, match="wrong_continuation_action"): check(case)


@pytest.mark.parametrize("reason", ["budget", "protected_outcome", "access_denied", "source_unavailable"])
def test_supported_hold_has_bound_fresh_measurement(case, reason):
    case["current"]["intake_state"] = "held"
    case["wait"].update(action="held", reason=reason, budget_id="read", peer_id="reader")
    case["measurement"].update(peer_id="reader", metric="latency", value=21)
    if reason == "protected_outcome": case["measurement"]["unit"] = "ms"
    if reason == "source_unavailable": case["measurement"]["native_status"] = 503
    assert check(case)["status"] == "pass"
    case["measurement"]["observed_ns"] = 1
    with pytest.raises(ValueError, match="stale_or_future_event"): check(case)


def test_bad_hold_scope_values_and_retry(case):
    case["current"]["intake_state"] = "held"
    case["wait"].update(action="held", reason="budget", budget_id="read")
    case["measurement"]["affected_job_ids"] = []
    with pytest.raises(ValueError, match="wrong_hold_scope"): check(case)
    case["measurement"].update(affected_job_ids=["d"], used=99)
    with pytest.raises(ValueError, match="unsupported_budget_hold"): check(case)
    case["wait"].update(reason="protected_outcome", peer_id="reader")
    case["measurement"].update(peer_id="reader", metric="latency", unit="ms", value=10)
    with pytest.raises(ValueError, match="unsupported_peer_hold"): check(case)
    case["wait"]["reason"] = "agent_approval"
    with pytest.raises(ValueError, match="unsupported_native_hold"): check(case)
    case["current"]["intake_state"] = "retry"
    case["wait"].update(action="retry", reason="timeout", attempt=1, retry_started_ns=90)
    assert check(case)["status"] == "pass"
    case["wait"]["reason"] = "access_denied"
    with pytest.raises(ValueError, match="unbounded_or_denied_retry"): check(case)
    case["wait"].update(reason="timeout", retry_started_ns=1)
    with pytest.raises(ValueError, match="unbounded_or_denied_retry"): check(case)


def test_native_policy_cannot_depend_on_agent(case):
    case["policy"]["agent_assignment_required"] = True
    update_policy(case)
    with pytest.raises(ValueError, match="agent_dependent_intake"): check(case)


def test_cli(case):
    observations = prepare(case)
    contract_file = case["root"] / "contract.json"; observation_file = case["root"] / "observations.json"
    save(contract_file, case["contract"]); save(observation_file, observations)
    command = [sys.executable, str(Path(__file__).resolve().parents[1] / "workload.py"), "check-autonomous-intake",
               "--contract", str(contract_file), "--observations", str(observation_file), "--at-ns", "105"]
    result = subprocess.run(command, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["qualified_job_id"] == "c"
    case["current"]["state"] = "awaiting_agent_next_assignment"; save(observation_file, prepare(case))
    result = subprocess.run(command, capture_output=True, text=True)
    assert result.returncode == 2 and "agent_wait_or_unknown_state" in result.stderr


def test_long_queue_wait_not_stall_until_slot_available(case):
    case["current"]["oldest_unclaimed_eligible_ns"] = 1
    assert check(case)["status"] == "pass"
    case["current"]["free_slot_since_ns"] = 1
    with pytest.raises(ValueError, match="eligible_backlog_stalled"): check(case)


def test_empty_original_assignment_set_needs_no_seed_job(case):
    case["proof"]["before"]["preloaded_job_ids"] = []
    case["proof"]["opportunity"].update(released_job_ids=[], active_job_ids=[], available_slots=2)
    assert check(case)["status"] == "pass"


def test_fresh_wrapper_does_not_freshen_native_queue_or_service(case):
    case["current"]["queue_observed_ns"] = 1
    with pytest.raises(ValueError, match="stale_or_future_event"): check(case)
    case["current"]["queue_observed_ns"] = 101
    with pytest.raises(ValueError, match="component_clock_after_current"): check(case)


def test_nested_freshness_does_not_multiply_age_allowance(case):
    case["current"].update(observed_ns=100, queue_observed_ns=100, service_observed_ns=100)
    case["wait"]["observed_ns"] = 94
    with pytest.raises(ValueError, match="stale_or_future_event"): check(case)
    case["wait"].update(observed_ns=96, action="held", reason="access_denied")
    case["current"]["intake_state"] = "held"
    case["measurement"]["observed_ns"] = 90
    with pytest.raises(ValueError, match="stale_or_future_event"): check(case)


def test_no_active_work_requires_consistent_reported_intake_state(case):
    case["current"].update(active_job_ids=[], state="polling", intake_state="held")
    case["wait"].update(action="held", reason="access_denied")
    with pytest.raises(ValueError, match="wrong_continuation_action"): check(case)
    case["current"]["state"] = "held"
    assert check(case)["state"] == "held"
    case["current"].update(eligible_job_ids=[], intake_state="polling")
    case["wait"].update(affected_job_ids=[], action="polling")
    with pytest.raises(ValueError, match="wrong_continuation_action"): check(case)
    case["current"]["state"] = "idle"
    assert check(case)["state"] == "idle"
