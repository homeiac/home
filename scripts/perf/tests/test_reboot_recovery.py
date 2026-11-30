"""Boot-recovery fixtures are synthetic: no host/service is restarted."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import subprocess
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from reboot_recovery import check_reboot_recovery


def save(path, value):
    data = json.dumps(value).encode()
    path.write_bytes(data)
    return {"path": str(path), "sha256": hashlib.sha256(data).hexdigest()}


@pytest.fixture
def case(tmp_path):
    readiness = {k: {"max_attempts": 3, "max_elapsed_ns": 10, "backoff_ns": 1,
                     "on_exhaustion": "defer_without_claim"} for k in ("storage", "network", "access")}
    policy = {"agent_heartbeat_required": False, "per_batch_agent_approval_required": False,
              "authority_enforcement": "runtime", "budget_enforcement": "runtime",
              "budgets": [{"id": "bytes", "limit": 1000, "unit": "bytes", "scope": "cumulative"}],
              "boot_recovery": {"trigger": "system_boot", "manager_domain": "system", "enabled": True,
                                "interactive_login_required": False, "reconcile_before_claim": True,
                                "readiness": readiness, "access_denied": "withhold",
                                "source_changed": "withhold", "source_deleted": "withhold"}}
    artifacts = [{"kind": k, "deployed_path": "/var/lib/example/" + k,
                  **save(tmp_path / k, policy if k == "operating_policy" else {"fixture": k})}
                 for k in ("runtime", "launcher", "service_config", "profile", "operating_policy")]
    contract = {"version": 1, "scope": "production", "host_id": "stable-host-A", "service_id": "example.service",
                "manager": "systemd", "deployment_id": "release-1", "queue_id": "queue-1",
                "max_observation_age_ns": 10, "max_qualification_age_ns": 100,
                "artifacts": artifacts, "paths": {"queue": "/var/lib/example/queue.db",
                                                   "checkpoints": "/var/lib/example/checkpoints"},
                "dependency_paths": ["/usr/bin/python3"]}
    common = {k: contract[k] for k in ("host_id", "service_id", "manager", "deployment_id", "queue_id")}
    common["artifact_sha256"] = {a["kind"]: a["sha256"] for a in artifacts}
    counter = lambda value: {"bytes": {"used": value, "epoch_id": "budget-epoch-1", "unit": "bytes"}}
    cp = lambda i: {"queue_id": "queue-1", "id": str(i)}
    current = {**deepcopy(common), "host_observed_ns": 100, "service_observed_ns": 100, "queue_observed_ns": 100,
               "loaded": True, "enabled": True, "state": "running", "manager_domain": "system",
               "boot_id": "boot-B", "instance_id": "native-2", "policy_sha256": artifacts[-1]["sha256"],
               "budget_counters": counter(110)}
    before = {"observed_ns": 10, "boot_id": "boot-A", "instance_id": "native-1",
              "completed_job_ids": ["a"], "checkpoint": cp(1), "budget_counters": counter(90)}
    event = {"host_id": "stable-host-A", "previous_boot_id": "boot-A", "boot_id": "boot-B", "started_ns": 20}
    after = {"observed_ns": 60, "boot_id": "boot-B", "instance_id": "native-2", "service_started_ns": 30,
             "ready_ns": 40, "first_claim_ns": 45, "interactive_login_present": False,
             "management_session_present": False, "completed_job_ids": ["a", "b"], "executed_job_ids": ["b"],
             "checkpoint": cp(2), "loaded_checkpoint": cp(1), "budget_counters": counter(100),
             "readiness": {k: {"state": "ready", "observed_ns": 35, "boot_id": "boot-B"} for k in readiness},
             "commits": [{"job_id": "b", "committed_ns": 50, "instance_id": "native-2", "output_sha256": "a" * 64}]}
    after["session_observation"] = {"from_ns": 20, "through_ns": 60,
                                    "interactive_login_events": [], "management_session_events": []}
    after["startup_event"] = {"trigger": "system_boot", "manager_domain": "system", "host_id": "stable-host-A",
                              "boot_id": "boot-B", "instance_id": "native-2", "started_ns": 30}
    after["reconciliation"] = {"host_id": "stable-host-A", "boot_id": "boot-B", "instance_id": "native-2",
                               "queue_id": "queue-1", "checkpoint": cp(1), "observed_ns": 38,
                               "claim_state": "recovered", "budget_counters": counter(90)}
    proof = {**deepcopy(common), "before": before, "boot_event": event, "after_boot": after}
    return contract, current, proof, policy, tmp_path


def inspect(case, at=105):
    c, current, proof, policy, root = case
    return check_reboot_recovery(c, {"current": save(root / "current", current),
                                    "qualification": save(root / "proof", proof)}, at)


def update_policy(case):
    contract, current, proof, policy, root = case
    artifact = next(a for a in contract["artifacts"] if a["kind"] == "operating_policy")
    artifact.update(save(root / "operating_policy", policy))
    for record in (current, proof):
        record["artifact_sha256"]["operating_policy"] = artifact["sha256"]
    current["policy_sha256"] = artifact["sha256"]


def test_native_boot_managers(case):
    for manager, domain in (("systemd", "system"), ("launchd", "system"), ("kubernetes", "cluster")):
        for record in case[:3]:
            record["manager"] = manager
        case[1]["manager_domain"] = domain
        case[2]["after_boot"]["startup_event"]["manager_domain"] = domain
        case[3]["boot_recovery"]["manager_domain"] = domain
        update_policy(case)
        assert inspect(case)["status"] == "pass"


@pytest.mark.parametrize("key,value,code", [
    ("version", True, "unsupported_version"), ("scope", "diagnostic", "not_production_scope"),
    ("host_id", "", "missing_identity"), ("manager", "codex", "unsupported_manager"),
    ("max_observation_age_ns", 0, "invalid_freshness_bound"), ("max_qualification_age_ns", True, "invalid_freshness_bound"),
    ("paths", {}, "missing_durable_state"), ("dependency_paths", [], "missing_dependency_inventory"),
])
def test_contract_failures(case, key, value, code):
    case[0][key] = value
    with pytest.raises(ValueError, match=code):
        inspect(case)


def test_missing_artifact_and_temporary_state(case):
    case[0]["artifacts"].append(deepcopy(case[0]["artifacts"][0]))
    with pytest.raises(ValueError, match="missing_or_duplicate_artifacts"):
        inspect(case)
    case[0]["artifacts"].pop()
    case[0]["paths"]["queue"] = "/run/queue.db"
    with pytest.raises(ValueError, match="ephemeral_deployment_dependency"):
        inspect(case)


@pytest.mark.parametrize("key,value,code", [
    ("trigger", "login", "not_native_boot_startup"),
    ("manager_domain", "gui/501", "not_native_boot_startup"),
    ("interactive_login_required", True, "not_native_boot_startup"),
    ("enabled", False, "not_native_boot_startup"),
    ("reconcile_before_claim", False, "missing_runtime_boot_controls"),
    ("readiness", {}, "missing_readiness_checks"),
    ("access_denied", "retry", "unsafe_readiness_classification"),
    ("source_changed", "ignore", "unsafe_readiness_classification"),
    ("source_deleted", "retry", "unsafe_readiness_classification"),
])
def test_boot_policy_failures(case, key, value, code):
    case[3]["boot_recovery"][key] = value
    update_policy(case)
    with pytest.raises(ValueError, match=code):
        inspect(case)


@pytest.mark.parametrize("key,value,code", [
    ("agent_heartbeat_required", True, "agent_dependent_boot"),
    ("per_batch_agent_approval_required", True, "agent_dependent_boot"),
    ("authority_enforcement", "agent", "missing_runtime_boot_controls"),
    ("budget_enforcement", "agent", "missing_runtime_boot_controls"),
    ("budgets", [], "missing_runtime_budgets"),
])
def test_agent_dependent_and_unbounded_policy(case, key, value, code):
    case[3][key] = value
    update_policy(case)
    with pytest.raises(ValueError, match=code):
        inspect(case)


@pytest.mark.parametrize("key,value", [("max_attempts", 0), ("max_elapsed_ns", 0), ("backoff_ns", 0),
                                      ("backoff_ns", 20), ("on_exhaustion", "ignore")])
def test_readiness_bounds(case, key, value):
    case[3]["boot_recovery"]["readiness"]["storage"][key] = value
    update_policy(case)
    with pytest.raises(ValueError, match="unbounded_readiness"):
        inspect(case)


@pytest.mark.parametrize("key,value", [("limit", float("nan")), ("limit", float("inf")), ("limit", True),
                                      ("limit", 0), ("unit", ""), ("scope", "unlimited")])
def test_invalid_budget(case, key, value):
    case[3]["budgets"][0][key] = value
    update_policy(case)
    with pytest.raises(ValueError, match="invalid_budget"):
        inspect(case)


def rolling(case, duration=200):
    case[3]["budgets"][0].update(scope="rolling", window_ns=duration, window_origin_ns=0, window_semantics="fixed_aligned")
    for r in (case[1], case[2]["before"], case[2]["after_boot"], case[2]["after_boot"]["reconciliation"]):
        r["budget_counters"]["bytes"].update(window_start_ns=0, window_end_ns=duration, window_id="window-0")
    update_policy(case)


def test_rolling_budget_preserves_same_window(case):
    rolling(case)
    assert inspect(case)["status"] == "pass"
    case[2]["after_boot"]["reconciliation"]["budget_counters"]["bytes"]["used"] = 0
    with pytest.raises(ValueError, match="budget_reset_after_boot"):
        inspect(case)


def test_rolling_budget_reset_only_after_actual_expiry(case):
    rolling(case, 50)
    for r in (case[2]["after_boot"],):
        r["budget_counters"]["bytes"].update(window_start_ns=50, window_end_ns=100, window_id="window-50", used=5)
    case[1]["budget_counters"]["bytes"].update(window_start_ns=100, window_end_ns=150, window_id="window-100", used=2)
    assert inspect(case)["status"] == "pass"
    case[3]["budgets"][0]["window_ns"] = 0
    update_policy(case)
    with pytest.raises(ValueError, match="invalid_budget_window"):
        inspect(case)


@pytest.mark.parametrize("key,value,code", [
    ("host_id", "stable-host-B", "wrong_identity"),
    ("artifact_sha256", {}, "wrong_artifact_binding"),
    ("host_observed_ns", 0, "stale_or_future_current"),
    ("service_observed_ns", 106, "stale_or_future_current"),
    ("queue_observed_ns", 0, "stale_or_future_current"),
    ("loaded", False, "service_not_boot_managed"), ("enabled", False, "service_not_boot_managed"),
    ("state", "stopped", "service_not_boot_managed"), ("manager_domain", "gui/501", "service_not_boot_managed"),
    ("policy_sha256", "wrong", "wrong_policy_binding"),
    ("boot_id", "boot-C", "unqualified_current_boot_or_instance"),
    ("instance_id", "native-3", "unqualified_current_boot_or_instance"),
])
def test_current_state_failures(case, key, value, code):
    case[1][key] = value
    with pytest.raises(ValueError, match=code):
        inspect(case)


@pytest.mark.parametrize("section,key,value,code", [
    (None, "host_id", "another-host", "wrong_identity"),
    ("boot_event", "host_id", "another-host", "wrong_boot_host"),
    ("boot_event", "previous_boot_id", "another-boot", "no_qualified_boot_change"),
    ("boot_event", "boot_id", "boot-A", "no_qualified_boot_change"),
    ("after_boot", "boot_id", "boot-C", "no_qualified_boot_change"),
    ("after_boot", "instance_id", "native-1", "no_new_service_instance"),
    ("after_boot", "service_started_ns", 15, "invalid_boot_timeline"),
    ("after_boot", "observed_ns", 106, "invalid_boot_timeline"),
    ("after_boot", "startup_event", {}, "wrong_auto_start_event"),
    ("after_boot", "interactive_login_present", True, "login_or_agent_dependency"),
    ("after_boot", "management_session_present", True, "login_or_agent_dependency"),
    ("after_boot", "readiness", {}, "missing_observed_readiness"),
    ("after_boot", "loaded_checkpoint", {"queue_id": "queue-1", "id": "0"}, "wrong_restored_checkpoint"),
    ("after_boot", "completed_job_ids", ["a"], "no_new_durable_progress"),
    ("after_boot", "executed_job_ids", ["a", "b"], "completed_work_recomputed"),
])
def test_boot_proof_failures(case, section, key, value, code):
    target = case[2] if section is None else case[2][section]
    target[key] = value
    with pytest.raises(ValueError, match=code):
        inspect(case)


@pytest.mark.parametrize("key,value", [("state", "denied"), ("observed_ns", 29), ("observed_ns", 41), ("boot_id", "boot-A")])
def test_actual_readiness_must_belong_to_new_boot(case, key, value):
    case[2]["after_boot"]["readiness"]["access"][key] = value
    with pytest.raises(ValueError, match="unready_boot_dependency"):
        inspect(case)


@pytest.mark.parametrize("key,value,code", [("used", 80, "budget_reset_after_boot"),
    ("used", float("nan"), "invalid_budget_counter"), ("used", 1001, "invalid_budget_counter"),
    ("epoch_id", "", "invalid_budget_counter"), ("epoch_id", "fresh-after-boot", "budget_reset_after_boot")])
def test_reboot_cannot_reset_budget(case, key, value, code):
    case[2]["after_boot"]["budget_counters"]["bytes"][key] = value
    with pytest.raises(ValueError, match=code):
        inspect(case)


def test_missing_counter_current_regression_and_old_proof(case):
    case[1]["budget_counters"] = {}
    with pytest.raises(ValueError, match="missing_budget_counters"):
        inspect(case)
    case[1]["budget_counters"] = deepcopy(case[2]["after_boot"]["budget_counters"])
    case[0]["max_observation_age_ns"] = 100
    case[1]["host_observed_ns"] = 59
    with pytest.raises(ValueError, match="current_predates_boot_proof"):
        inspect(case)
    case[1]["host_observed_ns"] = 100
    case[0]["max_qualification_age_ns"] = 1
    with pytest.raises(ValueError, match="invalid_boot_timeline"):
        inspect(case)
    with pytest.raises(ValueError, match="invalid_cutoff"):
        inspect(case, True)


def test_missing_proof_and_tampering_fail(case):
    contract, current, proof, policy, root = case
    with pytest.raises(KeyError):
        check_reboot_recovery(contract, {"current": save(root / "current", current)}, 105)
    Path(contract["artifacts"][0]["path"]).write_text("different")
    with pytest.raises(ValueError, match="digest_mismatch"):
        inspect(case)


@pytest.mark.parametrize("change,code", [
    ({"window_start_ns": 10, "window_end_ns": 210}, "invalid_rolling_window"),
    ({"window_start_ns": 200, "window_end_ns": 400}, "invalid_rolling_window"),
    ({"window_id": "new-same-window"}, "invalid_rolling_transition"),
    ({"unit": "seconds"}, "invalid_budget_counter"),
])
def test_invalid_rolling_reset_or_unit(case, change, code):
    rolling(case)
    case[2]["after_boot"]["budget_counters"]["bytes"].update(change)
    with pytest.raises(ValueError, match=code):
        inspect(case)


def test_restoration_precedes_work_and_keeps_each_counter(case):
    event = case[2]["after_boot"]["reconciliation"]
    event["observed_ns"] = 46
    with pytest.raises(ValueError, match="reconciliation_after_claim"):
        inspect(case)
    event["observed_ns"] = 38
    event["host_id"] = "other"
    with pytest.raises(ValueError, match="wrong_reconciliation_identity"):
        inspect(case)
    event["host_id"] = "stable-host-A"
    case[3]["budgets"].append({"id": "jobs", "limit": 1000, "unit": "jobs", "scope": "cumulative"})
    for r in (case[1], case[2]["before"], case[2]["after_boot"], event):
        r["budget_counters"]["jobs"] = {"used": 10, "epoch_id": "jobs-epoch", "unit": "jobs"}
    event["budget_counters"]["bytes"]["used"] = 80
    event["budget_counters"]["jobs"]["used"] = 100
    update_policy(case)
    with pytest.raises(ValueError, match="budget_reset_after_boot"):
        inspect(case)


def test_cli_pass_and_missing_boot_proof_fails(case):
    contract, current, proof, policy, root = case
    save(root / "contract.json", contract)
    observations = {"current": save(root / "current", current), "qualification": save(root / "proof", proof)}
    def run():
        save(root / "observations.json", observations)
        return subprocess.run([sys.executable, str(Path(__file__).resolve().parents[1] / "workload.py"),
                               "check-reboot-recovery", "--contract", str(root / "contract.json"),
                               "--observations", str(root / "observations.json"), "--at-ns", "105"],
                              capture_output=True, text=True)
    result = run()
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["status"] == "pass"
    observations.pop("qualification")
    assert run().returncode == 2


def test_sliding_window_cannot_pose_as_fixed_window(case):
    rolling(case)
    case[3]["budgets"][0]["window_semantics"] = "sliding"
    update_policy(case)
    with pytest.raises(ValueError, match="invalid_budget_window"):
        inspect(case)


@pytest.mark.parametrize("key,value", [("from_ns", 21), ("through_ns", 59),
    ("interactive_login_events", [{"at_ns": 25}]), ("management_session_events", [{"at_ns": 35}])])
def test_session_absence_covers_boot_to_new_output(case, key, value):
    case[2]["after_boot"]["session_observation"][key] = value
    with pytest.raises(ValueError, match="incomplete_session_absence_evidence"):
        inspect(case)
