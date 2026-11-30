"""Offline consistency checks for native boot recovery; never reboots a host.

Qualification must come from the same host/service/deployment as current state.
A synthetic or isolated-host result cannot certify another production host. Native
adapters must verify mounts, manager configuration, output bytes and boot events;
these checks do not establish truth from arbitrary JSON or authorize a reboot.
"""
import json
import math

from persistent_worker import REQUIRED_ARTIFACTS, checkpoint, durable, integer, jobs, progress, read_bound


DOMAINS = {"systemd": "system", "launchd": "system", "kubernetes": "cluster"}


def require(condition: bool, code: str) -> None:
    """Emit a stable failure without private receipt contents."""
    if not condition:
        raise ValueError("reboot:" + code)


def number(value: object) -> bool:
    """Reject nonfinite, negative and boolean budget readings."""
    return type(value) in (int, float) and math.isfinite(value) and value >= 0


def bind(record: dict, contract: dict, digests: dict) -> None:
    """Bind native evidence to one host, deployment and queue."""
    require(all(record[k] == contract[k] for k in
                ("host_id", "service_id", "manager", "deployment_id", "queue_id")), "wrong_identity")
    require(record["artifact_sha256"] == digests, "wrong_artifact_binding")


def counters(record: dict, accounted: dict, observed_ns: int) -> dict:
    """Validate per-budget units, epochs and native accounting windows."""
    values = record["budget_counters"]
    require(set(values) == set(accounted), "missing_budget_counters")
    for key, value in values.items():
        budget = accounted[key]
        require(number(value["used"]) and value["used"] <= budget["limit"]
                and value["unit"] == budget["unit"]
                and isinstance(value["epoch_id"], str) and bool(value["epoch_id"].strip()),
                "invalid_budget_counter")
        if budget["scope"] == "rolling":
            start, end = value["window_start_ns"], value["window_end_ns"]
            require(integer(start) and integer(end) and start <= observed_ns < end
                    and end - start == budget["window_ns"] and start >= budget["window_origin_ns"]
                    and (start - budget["window_origin_ns"]) % budget["window_ns"] == 0
                    and isinstance(value["window_id"], str) and bool(value["window_id"].strip()),
                    "invalid_rolling_window")
    return values


def conserved(previous: dict, resumed: dict, accounted: dict) -> None:
    """Forbid per-budget resets except after a pinned rolling window expires."""
    for key, budget in accounted.items():
        old, new = previous[key], resumed[key]
        require(old["epoch_id"] == new["epoch_id"], "budget_reset_after_boot")
        if budget["scope"] == "rolling" and new["window_start_ns"] != old["window_start_ns"]:
            require(new["window_start_ns"] >= old["window_end_ns"]
                    and new["window_id"] != old["window_id"], "invalid_rolling_transition")
        else:
            require(old["used"] <= new["used"], "budget_reset_after_boot")
            if budget["scope"] == "rolling":
                require(old["window_id"] == new["window_id"], "invalid_rolling_transition")


def check_reboot_recovery(contract: dict, observations: dict, at_ns: int) -> dict:
    """Validate boot-level recovery separately from process restart independence."""
    require(integer(at_ns) and at_ns > 0, "invalid_cutoff")
    require(type(contract.get("version")) is int and contract["version"] == 1, "unsupported_version")
    require(contract["scope"] == "production", "not_production_scope")
    require(all(isinstance(contract.get(k), str) and contract[k].strip() for k in
                ("host_id", "service_id", "deployment_id", "queue_id")), "missing_identity")
    require(contract["manager"] in DOMAINS, "unsupported_manager")
    for key in ("max_observation_age_ns", "max_qualification_age_ns"):
        require(integer(contract[key]) and contract[key] > 0, "invalid_freshness_bound")
    artifacts = contract["artifacts"]
    kinds = [a["kind"] for a in artifacts]
    require(len(kinds) == len(set(kinds)) and REQUIRED_ARTIFACTS <= set(kinds), "missing_or_duplicate_artifacts")
    payloads, digests = {}, {}
    for artifact in artifacts:
        durable(artifact["deployed_path"])
        payloads[artifact["kind"]] = read_bound(artifact)
        digests[artifact["kind"]] = artifact["sha256"]
    require({"queue", "checkpoints"} <= set(contract["paths"]), "missing_durable_state")
    for path in contract["paths"].values():
        durable(path)
    require(bool(contract["dependency_paths"]), "missing_dependency_inventory")
    for path in contract["dependency_paths"]:
        durable(path)
    policy = json.loads(payloads["operating_policy"])
    boot = policy["boot_recovery"]
    domain = DOMAINS[contract["manager"]]
    require(boot["trigger"] == "system_boot" and boot["manager_domain"] == domain
            and boot["interactive_login_required"] is False
            and boot["enabled"] is True, "not_native_boot_startup")
    require(policy["agent_heartbeat_required"] is False
            and policy["per_batch_agent_approval_required"] is False, "agent_dependent_boot")
    require(policy["authority_enforcement"] == "runtime" and policy["budget_enforcement"] == "runtime"
            and boot["reconcile_before_claim"] is True, "missing_runtime_boot_controls")
    readiness = boot["readiness"]
    require(set(readiness) == {"storage", "network", "access"}, "missing_readiness_checks")
    for check in readiness.values():
        require(integer(check["max_attempts"]) and check["max_attempts"] > 0
                and integer(check["max_elapsed_ns"]) and check["max_elapsed_ns"] > 0
                and integer(check["backoff_ns"]) and 0 < check["backoff_ns"] <= check["max_elapsed_ns"]
                and check["on_exhaustion"] == "defer_without_claim", "unbounded_readiness")
    require(boot["access_denied"] == "withhold" and boot["source_changed"] == "withhold"
            and boot["source_deleted"] == "withhold", "unsafe_readiness_classification")
    budgets = policy["budgets"]
    require(isinstance(budgets, list) and bool(budgets), "missing_runtime_budgets")
    jobs([b["id"] for b in budgets])
    for budget in budgets:
        require(number(budget["limit"]) and budget["limit"] > 0
                and isinstance(budget["unit"], str) and budget["unit"].strip()
                and budget["scope"] in {"concurrent", "cumulative", "rolling"}, "invalid_budget")
        if budget["scope"] == "rolling":
            require(integer(budget["window_ns"]) and budget["window_ns"] > 0
                    and integer(budget["window_origin_ns"])
                    and budget["window_semantics"] == "fixed_aligned", "invalid_budget_window")
    accounted = {b["id"]: b for b in budgets if b["scope"] in {"cumulative", "rolling"}}
    current = json.loads(read_bound(observations["current"]))
    proof = json.loads(read_bound(observations["qualification"]))
    for record in (current, proof):
        bind(record, contract, digests)
    for key in ("host_observed_ns", "service_observed_ns", "queue_observed_ns"):
        require(integer(current[key]) and 0 <= at_ns - current[key] <= contract["max_observation_age_ns"],
                "stale_or_future_current")
    require(current["loaded"] is True and current["enabled"] is True
            and current["state"] == "running" and current["manager_domain"] == domain,
            "service_not_boot_managed")
    require(current["policy_sha256"] == digests["operating_policy"], "wrong_policy_binding")
    before, event, after = (proof[k] for k in ("before", "boot_event", "after_boot"))
    require(event["host_id"] == contract["host_id"], "wrong_boot_host")
    require(all(isinstance(s["boot_id"], str) and s["boot_id"].strip() for s in (before, event, after))
            and before["boot_id"] != event["boot_id"] and after["boot_id"] == event["boot_id"]
            and event["previous_boot_id"] == before["boot_id"], "no_qualified_boot_change")
    require(all(isinstance(s["instance_id"], str) and s["instance_id"].strip() for s in (before, after))
            and before["instance_id"] != after["instance_id"], "no_new_service_instance")
    timeline = [before["observed_ns"], event["started_ns"], after["service_started_ns"],
                after["ready_ns"], after["first_claim_ns"], after["observed_ns"]]
    require(all(integer(t) for t in timeline) and all(a < b for a, b in zip(timeline, timeline[1:]))
            and 0 <= at_ns - timeline[-1] <= contract["max_qualification_age_ns"], "invalid_boot_timeline")
    start = after["startup_event"]
    require(start == {"trigger": "system_boot", "manager_domain": domain,
                      "host_id": contract["host_id"], "boot_id": event["boot_id"],
                      "instance_id": after["instance_id"], "started_ns": after["service_started_ns"]},
            "wrong_auto_start_event")
    require(after["interactive_login_present"] is False and after["management_session_present"] is False,
            "login_or_agent_dependency")
    sessions = after["session_observation"]
    require(sessions == {"from_ns": event["started_ns"], "through_ns": after["observed_ns"],
                         "interactive_login_events": [], "management_session_events": []},
            "incomplete_session_absence_evidence")
    require(set(after["readiness"]) == set(readiness), "missing_observed_readiness")
    for kind, observation in after["readiness"].items():
        require(observation["state"] == "ready" and integer(observation["observed_ns"])
                and after["service_started_ns"] <= observation["observed_ns"] <= after["ready_ns"]
                and observation["boot_id"] == event["boot_id"], "unready_boot_dependency")
    checkpoint(before["checkpoint"], contract["queue_id"])
    require(after["loaded_checkpoint"] == before["checkpoint"], "wrong_restored_checkpoint")
    progress(before, after, contract["queue_id"], after["first_claim_ns"])
    restored = after["reconciliation"]
    require(all(restored[k] == expected for k, expected in {
                "host_id": contract["host_id"], "boot_id": event["boot_id"],
                "instance_id": after["instance_id"], "queue_id": contract["queue_id"],
                "checkpoint": before["checkpoint"], "claim_state": "recovered"}.items()),
            "wrong_reconciliation_identity")
    require(integer(restored["observed_ns"])
            and after["service_started_ns"] < restored["observed_ns"] < after["first_claim_ns"],
            "reconciliation_after_claim")
    snapshots = ((before, before["observed_ns"]), (restored, restored["observed_ns"]),
                 (after, after["observed_ns"]), (current, current["queue_observed_ns"]))
    values = [counters(record, accounted, observed) for record, observed in snapshots]
    for previous, resumed in zip(values, values[1:]):
        conserved(previous, resumed, accounted)
    require(current["boot_id"] == event["boot_id"] and current["instance_id"] == after["instance_id"],
            "unqualified_current_boot_or_instance")
    require(all(current[k] >= after["observed_ns"] for k in
                ("host_observed_ns", "service_observed_ns", "queue_observed_ns")), "current_predates_boot_proof")
    return {"check": "reboot_recovery", "status": "pass", "host_id": contract["host_id"],
            "service_id": contract["service_id"], "at_ns": at_ns,
            "scope": "bound_native_receipts_not_os_verification_or_reboot_authorization"}
