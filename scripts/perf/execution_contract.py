"""Offline fail-closed checks on adapter receipts for every declared swarm member.

Checks neither grant resource access nor inspect remote processes. Adapters must
derive receipts from the real launcher, queue and process observers; a pass checks
bound evidence consistency, not the truth of arbitrary agent-authored assertions.
"""
import hashlib
import json
from pathlib import Path


def require(condition: bool, code: str) -> None:
    """Return stable public failure codes without exposing private payloads."""
    if not condition:
        raise ValueError("execution:" + code)


def integer(value: object) -> bool:
    """Accept nonnegative integers, excluding booleans."""
    return type(value) is int and value >= 0


def bound_file(reference: dict) -> bytes:
    """Verify a local artifact before interpreting its receipt."""
    path = Path(reference["path"])
    require(path.is_absolute(), "absolute_artifact_path_required")
    content = path.read_bytes()
    require(hashlib.sha256(content).hexdigest() == reference["sha256"], "artifact_digest_mismatch")
    return content


def read_decision(reference: dict, member: dict, at_ns: int, action: str) -> dict:
    """Bind a control decision to this member, generation, time and action."""
    record = json.loads(bound_file(reference))
    require(record["member_id"] == member["id"] and record["run_id"] == member["run_id"],
            "wrong_decision_identity")
    require(integer(record["observed_ns"]) and member["window"]["start_ns"] <= record["observed_ns"] <= at_ns,
            "wrong_decision_time")
    require(record["action"] == action, "wrong_decision_action")
    require(record["basis"] in {"input_unavailable", "remaining_work", "allocation_failure", "oom",
                                "repeated_crashes", "lost_progress", "protected_outcome",
                                "source_io_guard", "named_peer", "renewed_resource_budget"},
            "unsupported_decision_basis")
    return record


def check_execution(contract: dict, observations: dict, at_ns: int,
                    require_running: bool = False) -> dict:
    """Check an entire declared swarm at one explicit cutoff without actuating."""
    require(integer(at_ns) and at_ns > 0, "invalid_cutoff")
    require(type(contract.get("version")) is int and contract["version"] == 1,
            "unsupported_version")
    members = contract["members"]
    receipts = observations["members"]
    ids = [m["id"] for m in members]
    receipt_ids = [r["id"] for r in receipts]
    require(bool(ids) and len(ids) == len(set(ids)), "duplicate_or_empty_members")
    require(len(receipt_ids) == len(set(receipt_ids)) and set(ids) == set(receipt_ids),
            "missing_or_extra_member_receipt")
    indexed = {r["id"]: r for r in receipts}
    checked = []
    for member in members:
        require(all(isinstance(member.get(k), str) and member[k].strip()
                    for k in ("id", "run_id", "owner", "resource_owner")), "missing_owner_or_run")
        requested = member["requested_workers"]
        require(integer(requested) and requested > 0, "invalid_requested_workers")
        window = member["window"]
        times = [window[k] for k in ("start_ns", "renewal_review_ns", "latest_dispatch_ns", "hard_end_ns")]
        require(all(integer(t) for t in times) and times[0] < times[1] <= times[2] < times[3],
                "invalid_window_or_renewal_deadline")
        artifacts = member["artifacts"]
        kinds = [a["kind"] for a in artifacts]
        require(len(kinds) == len(set(kinds)) and {"runtime", "launcher", "session"} <= set(kinds),
                "missing_preflight_artifacts")
        for artifact in artifacts:
            bound_file(artifact)
        receipt = json.loads(bound_file(indexed[member["id"]]))
        require(receipt["run_id"] == member["run_id"] and receipt["member_id"] == member["id"],
                "wrong_run_receipt")
        require(receipt["artifact_sha256"] == {a["kind"]: a["sha256"] for a in artifacts},
                "execution_artifact_binding")
        observed = receipt["observed_ns"]
        age = member["max_observation_age_ns"]
        require(integer(age) and age > 0 and integer(observed) and 0 <= at_ns - observed <= age,
                "stale_or_future_observation")
        for key in ("queue_observed_ns", "floors_observed_ns"):
            require(integer(receipt[key]) and 0 <= at_ns - receipt[key] <= age,
                    "stale_or_future_" + key)
        require(receipt["policy"] == {"memory_pressure": "warning", "swap": "warning"},
                "pressure_only_stop_policy")
        active, launched = receipt["active_workers"], receipt["launched_workers"]
        require(integer(launched) and launched <= requested, "invalid_launched_count")
        require(active is None or integer(active) and active <= launched, "invalid_active_count")
        if active is not None:
            require(integer(receipt["process_observed_ns"])
                    and 0 <= at_ns - receipt["process_observed_ns"] <= age,
                    "stale_or_future_process_observation")
        if launched:
            require(integer(receipt["dispatched_ns"]) and times[0] <= receipt["dispatched_ns"] <= times[2]
                    and receipt["dispatched_ns"] <= observed, "dispatch_outside_window")
        state = receipt["state"]
        require(state in {"staging", "running", "blocked", "closed"}, "unknown_state")
        require(not active or times[0] <= at_ns < times[3], "active_outside_window")
        require(state != "closed" or active == 0, "closed_without_verified_zero")
        if require_running:
            require(state == "running" and active is not None and active > 0, "not_actually_running")
        if state == "running" and launched < requested:
            adjustment = receipt.get("adjustment", {})
            require(adjustment.get("reason") in {"input_unavailable", "measured_stepdown", "remaining_work"},
                    "silent_concurrency_reduction")
            record = read_decision(adjustment["evidence"], member, at_ns, adjustment["reason"])
            if adjustment["reason"] != "measured_stepdown":
                require(record["basis"] == adjustment["reason"], "adjustment_basis_mismatch")
        if receipt.get("stop_reason") in {"memory_pressure", "swap", "pressure_threshold"}:
            raise ValueError("execution:pressure_only_stop")
        queue = receipt["queue"]
        counts = list(queue["states"].values())
        require(bool(counts) and all(integer(c) for c in counts) and integer(queue["total"])
                and sum(counts) == queue["total"], "queue_scope_mismatch")
        require(integer(receipt["ready_backlog"]), "invalid_backlog")
        if receipt["ready_backlog"] and at_ns >= times[1]:
            decision = receipt.get("continuation", {})
            require(decision.get("action") in {"renew", "handoff", "hold"}
                    and decision.get("owner") == member["resource_owner"], "renewal_decision_overdue")
            record = read_decision(decision["evidence"], member, at_ns, decision["action"])
            require(record["owner"] == member["resource_owner"], "wrong_decision_owner")
        floors = receipt["protected_floors"]
        require(len({f["id"] for f in floors}) == len(floors), "duplicate_floor_observation")
        floor_map = {f["id"]: f for f in floors}
        for floor in member["protected_floors"]:
            actual = floor_map.get(floor["id"], {})
            require(all(integer(floor[k]) and integer(actual.get(k))
                        and actual[k] >= floor[k] for k in ("workers", "duty_percent")),
                    "protected_floor_reduced_or_unknown")
            require(floor["duty_percent"] <= 100 and actual["duty_percent"] <= 100,
                    "invalid_request_duty")
        checked.append({"id": member["id"], "state": state, "active_workers": active})
    return {"check": "execution_contract", "status": "pass", "at_ns": at_ns,
            "members": checked, "scope": "bound_adapter_receipts_not_execution_authorization"}
