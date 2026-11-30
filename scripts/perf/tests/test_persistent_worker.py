"""Fabricated receipt regressions; no service, media, or remote execution."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys
import subprocess

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from persistent_worker import check_persistent_worker, durable


def save(path, value):
    data = json.dumps(value).encode()
    path.write_bytes(data)
    return {"path": str(path), "sha256": hashlib.sha256(data).hexdigest()}


@pytest.fixture
def case(tmp_path):
    policy = {"agent_heartbeat_required": False, "per_batch_agent_approval_required": False,
              "budget_enforcement": "runtime", "authority_enforcement": "runtime",
              "restart": "on_failure", "reconcile_before_claim": True,
              "budgets": [{"id": "cpu", "unit": "cores", "limit": 2, "scope": "concurrent"}],
              "retry": {"max_attempts": 3, "max_elapsed_ns": 20, "backoff_ns": 2,
                        "retryable": ["timeout", "connection_error"], "access_denied": "withhold",
                        "source_changed": "withhold", "source_deleted": "withhold", "on_exhaustion": "isolate_source"}}
    artifacts = [{"kind": k, "deployed_path": "/var/lib/example/" + k,
                  **save(tmp_path / k, policy if k == "operating_policy" else {"fixture": k})}
                 for k in ("runtime", "launcher", "service_config", "profile", "operating_policy")]
    contract = {"version": 1, "scope": "production", "manager": "systemd", "service_id": "example.service",
                "deployment_id": "release-1", "queue_id": "queue-1", "max_observation_age_ns": 10,
                "max_qualification_age_ns": 100, "artifacts": artifacts,
                "paths": {"queue": "/var/lib/example/queue.db", "checkpoints": "/var/lib/example/checkpoints"},
                "dependency_paths": ["/usr/bin/python3", "/var/lib/example/model"]}
    common = {k: contract[k] for k in ("service_id", "manager", "deployment_id", "queue_id")}
    common["artifact_sha256"] = {a["kind"]: a["sha256"] for a in artifacts}
    current = {**deepcopy(common), "service_observed_ns": 100, "queue_observed_ns": 100,
               "loaded": True, "enabled": True, "state": "running", "instance_id": "native-2",
               "policy_sha256": artifacts[-1]["sha256"]}
    cp = lambda i: {"queue_id": "queue-1", "id": str(i)}
    proof = {**deepcopy(common), "agent_disconnected_ns": 20, "restart_requested_ns": 40,
             "before": {"observed_ns": 10, "instance_id": "native-1", "completed_job_ids": ["a"], "checkpoint": cp(1)},
             "after_disconnect": {"observed_ns": 30, "instance_id": "native-1", "management_session_present": False,
                                  "completed_job_ids": ["a", "b"], "executed_job_ids": ["b"], "checkpoint": cp(2)},
             "after_restart": {"observed_ns": 50, "instance_id": "native-2", "management_session_present": False,
                               "completed_job_ids": ["a", "b", "c"], "executed_job_ids": ["c"],
                               "checkpoint": cp(3), "loaded_checkpoint": cp(2)}}
    proof["management_session_id"] = "probe-1"
    proof["disconnect_event"] = {"management_session_id": "probe-1", "observed_ns": 20, "state": "absent"}
    for name in ("before", "after_disconnect", "after_restart"):
        proof[name]["management_session_id"] = "probe-1"
    proof["before"]["management_session_present"] = True
    for name, job, timestamp, instance in (("after_disconnect", "b", 25, "native-1"),
                                            ("after_restart", "c", 45, "native-2")):
        proof[name]["commits"] = [{"job_id": job, "committed_ns": timestamp,
                                 "instance_id": instance, "output_sha256": "a" * 64}]
    return contract, current, proof, policy, tmp_path


def inspect(case, at=105):
    contract, current, proof, policy, root = case
    return check_persistent_worker(contract, {"current": save(root / "current", current),
                                            "qualification": save(root / "proof", proof)}, at)


def update_policy(case):
    contract, current, proof, policy, root = case
    artifact = next(a for a in contract["artifacts"] if a["kind"] == "operating_policy")
    artifact.update(save(root / "operating_policy", policy))
    for r in (current, proof):
        r["artifact_sha256"]["operating_policy"] = artifact["sha256"]
    current["policy_sha256"] = artifact["sha256"]


def test_qualified_native_production(case):
    for manager in ("systemd", "launchd", "kubernetes"):
        for record in case[:3]:
            record["manager"] = manager
        assert inspect(case)["status"] == "pass"


@pytest.mark.parametrize("key,value,code", [
    ("version", True, "unsupported_version"), ("scope", "diagnostic", "not_production_scope"),
    ("service_id", "", "missing_identity"), ("manager", "codex", "unsupported_service_manager"),
    ("max_observation_age_ns", 0, "invalid_freshness_bound"),
    ("max_qualification_age_ns", True, "invalid_freshness_bound"),
    ("paths", {}, "missing_durable_state"), ("dependency_paths", [], "missing_dependency_inventory"),
])
def test_contract_failures(case, key, value, code):
    case[0][key] = value
    with pytest.raises(ValueError, match=code):
        inspect(case)


@pytest.mark.parametrize("path", ["/tmp/runtime", "/private/tmp/x", "/var/folders/a", "/private/var/folders/a", "/tmp", "/run/a", "/var/run/a", "/private/var/run/a", "/dev/shm/a", "/var/tmp/a", "/private/var/tmp/a"])
def test_temporary_paths_fail(case, path):
    case[0]["dependency_paths"] = [path]
    with pytest.raises(ValueError, match="ephemeral_deployment_dependency"):
        inspect(case)


def test_symlink_and_relative_paths_fail(tmp_path):
    link = tmp_path / "durable-looking"
    link.symlink_to(tmp_path / "actual")
    with pytest.raises(ValueError, match="ephemeral_deployment_dependency"):
        durable(str(link))
    with pytest.raises(ValueError, match="absolute_deployment_path_required"):
        durable("relative/runtime")
    with pytest.raises(ValueError, match="invalid_durable_path"):
        durable("")


@pytest.mark.parametrize("key,value,code", [
    ("agent_heartbeat_required", True, "agent_dependent_operation"),
    ("per_batch_agent_approval_required", True, "agent_dependent_operation"),
    ("budget_enforcement", "agent", "agent_dependent_controls"),
    ("authority_enforcement", "agent", "agent_dependent_controls"),
    ("restart", "never", "missing_native_recovery"),
    ("reconcile_before_claim", False, "missing_native_recovery"),
])
def test_agent_dependency_policy(case, key, value, code):
    case[3][key] = value
    update_policy(case)
    with pytest.raises(ValueError, match=code):
        inspect(case)


@pytest.mark.parametrize("key,value,code", [
    ("max_attempts", 0, "unbounded_retry"), ("max_elapsed_ns", 0, "unbounded_retry"),
    ("backoff_ns", 0, "unbounded_retry"), ("backoff_ns", 30, "unbounded_retry"),
    ("retryable", ["access_denied"], "unsafe_retry_classification"),
    ("retryable", [], "unsafe_retry_classification"),
    ("access_denied", "retry", "unsafe_retry_classification"),
    ("source_changed", "retry", "unsafe_retry_classification"),
    ("source_deleted", "retry", "unsafe_retry_classification"),
    ("on_exhaustion", "stop_all", "unsafe_retry_classification"),
])
def test_bounded_source_recovery(case, key, value, code):
    case[3]["retry"][key] = value
    update_policy(case)
    with pytest.raises(ValueError, match=code):
        inspect(case)


@pytest.mark.parametrize("key,value,code", [
    ("service_id", "another.service", "wrong_identity"), ("artifact_sha256", {}, "wrong_artifact_binding"),
    ("service_observed_ns", 1, "stale_or_future_current_state"),
    ("queue_observed_ns", 106, "stale_or_future_current_state"),
    ("loaded", False, "service_not_running"), ("enabled", False, "service_not_running"),
    ("state", "stopped", "service_not_running"), ("instance_id", "", "missing_native_instance"),
    ("policy_sha256", "wrong", "wrong_policy_binding"),
])
def test_current_observation_binding(case, key, value, code):
    case[1][key] = value
    with pytest.raises(ValueError, match=code):
        inspect(case)


@pytest.mark.parametrize("section,key,value,code", [
    (None, "queue_id", "wrong", "wrong_identity"),
    (None, "agent_disconnected_ns", 30, "invalid_qualification_time"),
    ("after_restart", "observed_ns", 106, "invalid_qualification_time"),
    ("after_restart", "instance_id", "native-1", "missing_disconnect_or_restart_survival"),
    ("after_disconnect", "instance_id", "other", "missing_disconnect_or_restart_survival"),
    ("before", "instance_id", "", "missing_qualification_instance"),
    ("after_disconnect", "management_session_present", True, "management_session_still_required"),
    ("after_restart", "management_session_present", True, "management_session_still_required"),
    ("after_disconnect", "completed_job_ids", ["a"], "no_new_durable_progress"),
    ("after_restart", "completed_job_ids", ["a", "b"], "no_new_durable_progress"),
    ("after_restart", "completed_job_ids", ["a", "c"], "no_new_durable_progress"),
    ("after_restart", "executed_job_ids", ["a", "c"], "completed_work_recomputed"),
    ("after_restart", "executed_job_ids", [], "completed_work_recomputed"),
    ("after_restart", "completed_job_ids", ["a", "b", "c", "c"], "duplicate_job_ids"),
    ("after_restart", "completed_job_ids", ["a", 1], "invalid_job_ids"),
    ("after_restart", "loaded_checkpoint", {"queue_id": "other", "id": "2"}, "wrong_restart_checkpoint"),
    ("before", "checkpoint", {"queue_id": "queue-1", "id": ""}, "invalid_checkpoint"),
])
def test_lifecycle_evidence_rejects_false_progress(case, section, key, value, code):
    target = case[2] if section is None else case[2][section]
    target[key] = value
    with pytest.raises(ValueError, match=code):
        inspect(case)


def test_old_proof_and_bad_cutoff(case):
    case[0]["max_qualification_age_ns"] = 10
    with pytest.raises(ValueError, match="invalid_qualification_time"):
        inspect(case)
    with pytest.raises(ValueError, match="invalid_cutoff"):
        inspect(case, True)


def test_missing_and_tampered_artifacts(case):
    case[0]["artifacts"].append(deepcopy(case[0]["artifacts"][0]))
    with pytest.raises(ValueError, match="missing_or_duplicate_artifacts"):
        inspect(case)
    case[0]["artifacts"].pop()
    Path(case[0]["artifacts"][0]["path"]).write_text("tampered")
    with pytest.raises(ValueError, match="digest_mismatch"):
        inspect(case)
    case[0]["artifacts"][0]["path"] = "relative"
    with pytest.raises(ValueError, match="absolute_receipt_path_required"):
        inspect(case)


def test_absent_qualification_never_passes(case):
    contract, current, proof, policy, root = case
    with pytest.raises(KeyError):
        check_persistent_worker(contract, {"current": save(root / "current", current)}, 105)


def test_current_instance_and_clocks_follow_qualification(case):
    case[1]["instance_id"] = "old-native-instance"
    with pytest.raises(ValueError, match="unqualified_current_instance"):
        inspect(case)
    case[1]["instance_id"] = "native-2"
    case[0]["max_observation_age_ns"] = 100
    case[1]["queue_observed_ns"] = 49
    with pytest.raises(ValueError, match="current_state_predates_qualification"):
        inspect(case)


def test_cli_pass_and_missing_proof_fails(case):
    contract, current, proof, policy, root = case
    save(root / "contract.json", contract)
    observations = {"current": save(root / "current", current),
                    "qualification": save(root / "proof", proof)}
    def run():
        save(root / "observations.json", observations)
        return subprocess.run([sys.executable, str(Path(__file__).resolve().parents[1] / "workload.py"),
                               "check-persistent-worker", "--contract", str(root / "contract.json"),
                               "--observations", str(root / "observations.json"), "--at-ns", "105"],
                              capture_output=True, text=True)
    result = run()
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["status"] == "pass"
    observations.pop("qualification")
    assert run().returncode == 2


@pytest.mark.parametrize("budget", [
    [], [{"id": "x", "unit": "cores", "limit": float("nan"), "scope": "concurrent"}],
    [{"id": "x", "unit": "cores", "limit": float("inf"), "scope": "concurrent"}],
    [{"id": "x", "unit": "cores", "limit": True, "scope": "concurrent"}],
    [{"id": "x", "unit": "cores", "limit": 0, "scope": "concurrent"}],
    [{"id": "x", "unit": "", "limit": 1, "scope": "concurrent"}],
    [{"id": "x", "unit": "cores", "limit": 1, "scope": "unlimited"}],
    [{"id": "x", "unit": "bytes", "limit": 1, "scope": "rolling", "window_ns": 0}],
])
def test_runtime_budget_failures(case, budget):
    case[3]["budgets"] = budget
    update_policy(case)
    with pytest.raises(ValueError, match="budget"):
        inspect(case)


def test_rolling_budget_and_always_restart(case):
    case[3]["budgets"][0].update(scope="rolling", window_ns=10)
    case[3]["restart"] = "always"
    update_policy(case)
    assert inspect(case)["status"] == "pass"


@pytest.mark.parametrize("section,key,value", [
    ("before", "management_session_present", False),
    ("before", "management_session_id", "other"),
    ("after_restart", "management_session_id", "other"),
    ("disconnect_event", "management_session_id", "other"),
    ("disconnect_event", "observed_ns", 21),
    ("disconnect_event", "state", "connected"),
])
def test_disconnect_is_same_preexisting_management_probe(case, section, key, value):
    case[2][section][key] = value
    with pytest.raises(ValueError, match="wrong_management_disconnect"):
        inspect(case)


@pytest.mark.parametrize("key,value,code", [
    ("job_id", "other", "unbound_durable_commits"),
    ("committed_ns", 39, "wrong_commit_time_or_instance"),
    ("committed_ns", 51, "wrong_commit_time_or_instance"),
    ("instance_id", "native-1", "wrong_commit_time_or_instance"),
    ("output_sha256", "", "missing_output_digest"),
    ("output_sha256", "z" * 64, "missing_output_digest"),
])
def test_new_output_has_native_instance_time_and_digest(case, key, value, code):
    case[2]["after_restart"]["commits"][0][key] = value
    with pytest.raises(ValueError, match=code):
        inspect(case)


def test_resolved_temporary_target_rejected_from_durable_lexical_path(monkeypatch):
    original = Path.resolve
    def resolve(path, *args, **kwargs):
        if str(path) == "/var/lib/example/durable-looking-link":
            return Path("/private/tmp/actual-runtime")
        return original(path, *args, **kwargs)
    monkeypatch.setattr(Path, "resolve", resolve)
    with pytest.raises(ValueError, match="ephemeral_deployment_dependency"):
        durable("/var/lib/example/durable-looking-link")


def test_missing_runtime_artifact_fails(case):
    case[0]["artifacts"] = [a for a in case[0]["artifacts"] if a["kind"] != "runtime"]
    with pytest.raises(ValueError, match="missing_or_duplicate_artifacts"):
        inspect(case)
