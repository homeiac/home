"""Offline checks for agent-independent production, using bound native receipts.

A pass establishes receipt consistency only, not OS state or authorization. Native
adapters must inventory all runtime dependencies and derive observations from the
service manager, queue, and actual disconnect/restart qualification. This module
never starts or stops services. Receipt copies may live in a temporary test root;
deployed dependencies, queues, and checkpoints may not.
"""
import hashlib
import json
import math
from pathlib import Path


EPHEMERAL_ROOTS = ("/tmp", "/private/tmp", "/var/tmp", "/private/var/tmp",
                   "/var/folders", "/private/var/folders", "/run", "/var/run",
                   "/private/var/run", "/dev/shm")
REQUIRED_ARTIFACTS = {"runtime", "launcher", "service_config", "profile", "operating_policy"}


def require(condition: bool, code: str) -> None:
    """Raise a stable diagnostic without exposing private receipt values."""
    if not condition:
        raise ValueError("persistence:" + code)


def integer(value: object) -> bool:
    """Accept nonnegative integer timestamps/counts, never booleans."""
    return type(value) is int and value >= 0


def durable(path: str) -> str:
    """Reject lexical and resolved temporary deployment dependencies."""
    require(isinstance(path, str) and bool(path.strip()), "invalid_durable_path")
    original = Path(path)
    require(original.is_absolute(), "absolute_deployment_path_required")
    resolved = original.resolve()
    require(not any(p == Path(root) or Path(root) in p.parents
                    for p in (original, resolved) for root in EPHEMERAL_ROOTS),
            "ephemeral_deployment_dependency")
    return str(resolved)


def read_bound(reference: dict) -> bytes:
    """Rehash a local copy of evidence before interpreting it."""
    path = Path(reference["path"])
    require(path.is_absolute(), "absolute_receipt_path_required")
    content = path.read_bytes()
    require(hashlib.sha256(content).hexdigest() == reference["sha256"], "digest_mismatch")
    return content


def identity(record: dict, contract: dict, digests: dict) -> None:
    """Bind every observation to the exact service deployment and source queue."""
    require(all(record[key] == contract[key] for key in
                ("service_id", "manager", "deployment_id", "queue_id")), "wrong_identity")
    require(record["artifact_sha256"] == digests, "wrong_artifact_binding")


def jobs(value: list) -> set:
    """Require stable unique job identities rather than replay-inflatable counts."""
    require(isinstance(value, list) and all(isinstance(v, str) and v.strip() for v in value),
            "invalid_job_ids")
    result = set(value)
    require(len(result) == len(value), "duplicate_job_ids")
    return result


def checkpoint(value: dict, queue_id: str) -> None:
    """Require a queue-scoped stable checkpoint identity."""
    require(value["queue_id"] == queue_id and isinstance(value["id"], str)
            and bool(value["id"].strip()), "invalid_checkpoint")


def progress(before: dict, after: dict, queue_id: str, boundary_ns: int) -> None:
    """Require new durable work without re-executing previously completed jobs."""
    old, new = jobs(before["completed_job_ids"]), jobs(after["completed_job_ids"])
    executed = jobs(after["executed_job_ids"])
    require(old < new, "no_new_durable_progress")
    require(not old & executed and new - old <= executed, "completed_work_recomputed_or_unexplained")
    checkpoint(after["checkpoint"], queue_id)
    commits = after["commits"]
    require(jobs([c["job_id"] for c in commits]) == new - old, "unbound_durable_commits")
    for commit in commits:
        require(integer(commit["committed_ns"]) and boundary_ns < commit["committed_ns"] <= after["observed_ns"]
                and commit["instance_id"] == after["instance_id"], "wrong_commit_time_or_instance")
        digest = commit["output_sha256"]
        require(isinstance(digest, str) and len(digest) == 64
                and all(c in "0123456789abcdef" for c in digest), "missing_output_digest")


def check_persistent_worker(contract: dict, observations: dict, at_ns: int) -> dict:
    """Check production deployment, current native state and lifecycle evidence.

    Finite diagnostics must use their own bounded execution check. They cannot be
    passed off as agent-independent production by omitting lifecycle evidence.
    """
    require(integer(at_ns) and at_ns > 0, "invalid_cutoff")
    require(type(contract.get("version")) is int and contract["version"] == 1,
            "unsupported_version")
    require(contract["scope"] == "production", "not_production_scope")
    require(all(isinstance(contract.get(k), str) and contract[k].strip() for k in
                ("service_id", "deployment_id", "queue_id")), "missing_identity")
    require(contract["manager"] in {"systemd", "launchd", "kubernetes"}, "unsupported_service_manager")
    for key in ("max_observation_age_ns", "max_qualification_age_ns"):
        require(integer(contract[key]) and contract[key] > 0, "invalid_freshness_bound")
    artifacts = contract["artifacts"]
    kinds = [a["kind"] for a in artifacts]
    require(len(kinds) == len(set(kinds)) and REQUIRED_ARTIFACTS <= set(kinds),
            "missing_or_duplicate_artifacts")
    digests, payloads = {}, {}
    for artifact in artifacts:
        durable(artifact["deployed_path"])
        payloads[artifact["kind"]] = read_bound(artifact)
        digests[artifact["kind"]] = artifact["sha256"]
    paths = contract["paths"]
    require({"queue", "checkpoints"} <= set(paths), "missing_durable_state")
    for path in paths.values():
        durable(path)
    require(bool(contract["dependency_paths"]), "missing_dependency_inventory")
    for path in contract["dependency_paths"]:
        durable(path)
    policy = json.loads(payloads["operating_policy"])
    require(policy["agent_heartbeat_required"] is False
            and policy["per_batch_agent_approval_required"] is False,
            "agent_dependent_operation")
    require(policy["budget_enforcement"] == "runtime"
            and policy["authority_enforcement"] == "runtime", "agent_dependent_controls")
    budgets = policy["budgets"]
    require(isinstance(budgets, list) and bool(budgets), "missing_runtime_budgets")
    require(len(jobs([b["id"] for b in budgets])) == len(budgets), "invalid_budget_ids")
    for budget in budgets:
        require(isinstance(budget["unit"], str) and bool(budget["unit"].strip())
                and type(budget["limit"]) in (int, float) and math.isfinite(budget["limit"])
                and budget["limit"] > 0 and budget["scope"] in {"cumulative", "rolling", "concurrent"},
                "invalid_runtime_budget")
        if budget["scope"] == "rolling":
            require(integer(budget["window_ns"]) and budget["window_ns"] > 0, "invalid_budget_window")
    require(policy["restart"] in {"on_failure", "always"} and policy["reconcile_before_claim"] is True,
            "missing_native_recovery")
    retry = policy["retry"]
    require(integer(retry["max_attempts"]) and retry["max_attempts"] > 0
            and integer(retry["max_elapsed_ns"]) and retry["max_elapsed_ns"] > 0
            and integer(retry["backoff_ns"]) and 0 < retry["backoff_ns"] <= retry["max_elapsed_ns"],
            "unbounded_retry")
    require(set(retry["retryable"]) <= {"timeout", "connection_error", "service_unavailable"}
            and bool(retry["retryable"])
            and retry["access_denied"] == "withhold"
            and retry["source_changed"] == "withhold"
            and retry["source_deleted"] == "withhold"
            and retry["on_exhaustion"] == "isolate_source", "unsafe_retry_classification")
    current = json.loads(read_bound(observations["current"]))
    identity(current, contract, digests)
    for key in ("service_observed_ns", "queue_observed_ns"):
        require(integer(current[key]) and 0 <= at_ns - current[key] <= contract["max_observation_age_ns"],
                "stale_or_future_current_state")
    require(current["loaded"] is True and current["enabled"] is True
            and current["state"] == "running", "service_not_running")
    require(isinstance(current["instance_id"], str) and bool(current["instance_id"].strip()),
            "missing_native_instance")
    require(current["policy_sha256"] == digests["operating_policy"], "wrong_policy_binding")
    proof = json.loads(read_bound(observations["qualification"]))
    identity(proof, contract, digests)
    before, disconnected, restarted = (proof[k] for k in ("before", "after_disconnect", "after_restart"))
    timeline = [before["observed_ns"], proof["agent_disconnected_ns"], disconnected["observed_ns"],
                proof["restart_requested_ns"], restarted["observed_ns"]]
    require(all(integer(t) for t in timeline) and all(a < b for a, b in zip(timeline, timeline[1:]))
            and 0 <= at_ns - timeline[-1] <= contract["max_qualification_age_ns"], "invalid_qualification_time")
    require(all(isinstance(s["instance_id"], str) and s["instance_id"].strip()
                for s in (before, disconnected, restarted)), "missing_qualification_instance")
    require(before["instance_id"] == disconnected["instance_id"]
            and restarted["instance_id"] != disconnected["instance_id"], "missing_disconnect_or_restart_survival")
    require(disconnected["management_session_present"] is False
            and restarted["management_session_present"] is False, "management_session_still_required")
    session = proof["management_session_id"]
    require(isinstance(session, str) and bool(session.strip())
            and before["management_session_present"] is True
            and all(s["management_session_id"] == session for s in (before, disconnected, restarted))
            and proof["disconnect_event"]["management_session_id"] == session
            and proof["disconnect_event"]["observed_ns"] == proof["agent_disconnected_ns"]
            and proof["disconnect_event"]["state"] == "absent", "wrong_management_disconnect")
    checkpoint(before["checkpoint"], contract["queue_id"])
    progress(before, disconnected, contract["queue_id"], proof["agent_disconnected_ns"])
    require(restarted["loaded_checkpoint"] == disconnected["checkpoint"], "wrong_restart_checkpoint")
    progress(disconnected, restarted, contract["queue_id"], proof["restart_requested_ns"])
    require(current["instance_id"] == restarted["instance_id"], "unqualified_current_instance")
    require(all(current[k] >= restarted["observed_ns"] for k in
                ("service_observed_ns", "queue_observed_ns")), "current_state_predates_qualification")
    return {"check": "persistent_worker", "status": "pass", "service_id": contract["service_id"],
            "at_ns": at_ns, "scope": "bound_native_receipts_not_os_verification_or_authorization"}
