"""Offline acceptance of autonomous intake beyond a preloaded job cohort.

Complements persistent-worker lifecycle checks; does not replace them, discover
native state, authorize claims, start jobs, or pause production. Adapters must
establish the authenticity/completeness of bound native inventory and event logs.
"""
import json
import math

from execution_contract import bound_file, integer

IDENTITY = ("workload_id", "host_id", "deployment_id", "service_id", "dispatcher_id", "queue_id", "source_id")


def require(condition: bool, code: str) -> None:
    """Raise a stable diagnostic without exposing private queue contents."""
    if not condition:
        raise ValueError("intake:" + code)


def text(value: object) -> bool:
    """Require a nonempty identity or unit."""
    return isinstance(value, str) and bool(value.strip())


def numeric(value: object) -> bool:
    """Reject booleans/nonfinite quantities in native hold measurements."""
    return type(value) in (int, float) and math.isfinite(value) and value >= 0


def ids(value: object) -> set:
    """Reject missing/duplicate job identities, rather than crediting counts."""
    require(isinstance(value, list) and all(text(i) for i in value), "invalid_job_ids")
    require(len(value) == len(set(value)), "duplicate_job_ids")
    return set(value)


def read(reference: dict) -> dict:
    """Parse only digest-matching local evidence bytes."""
    return json.loads(bound_file(reference))


def bind(record: dict, contract: dict, digests: dict) -> None:
    """Every native event belongs to the same dispatcher/source/queue generation."""
    require(all(record[k] == contract[k] for k in IDENTITY)
            and record["artifact_sha256"] == digests, "wrong_event_binding")


def clock(record: dict, end: int, age: int) -> None:
    """Do not let a fresh wrapper freshen old component observations."""
    require(integer(record["observed_ns"]) and 0 <= end - record["observed_ns"] <= age, "stale_or_future_event")


def check_autonomous_intake(contract: dict, observations: dict, at_ns: int) -> dict:
    """Check native intake qualification and current liveness without actuation."""
    require(type(contract["version"]) is int and contract["version"] == 1
            and contract["scope"] == "ongoing_production" and integer(at_ns) and at_ns > 0
            and all(text(contract[k]) for k in IDENTITY), "invalid_contract")
    require(all(integer(contract[k]) and contract[k] > 0 for k in
                ("max_observation_age_ns",)), "invalid_freshness")
    artifacts = contract["artifacts"]
    kinds = [a["kind"] for a in artifacts]
    require(len(kinds) == len(set(kinds)) and {"source", "config", "dispatcher"} <= set(kinds), "missing_artifacts")
    payloads = {a["kind"]: bound_file(a) for a in artifacts}
    digests = {a["kind"]: a["sha256"] for a in artifacts}
    policy = json.loads(payloads["config"])["intake"]
    require(policy["mode"] == "continuous" and policy["agent_assignment_required"] is False
            and integer(policy["poll_interval_ns"]) and policy["poll_interval_ns"] > 0, "agent_dependent_intake")
    proof = read(observations["qualification"])
    bind(proof, contract, digests)
    clock(proof, at_ns, at_ns)
    before, disconnect, opportunity, discovery, claim, commit, absent = [proof[k] for k in
        ("before", "disconnect", "opportunity", "discovery", "claim", "commit", "management_absent")]
    for event in (before, disconnect, opportunity, discovery, claim, commit, absent):
        bind(event, contract, digests)
        clock(event, proof["observed_ns"], proof["observed_ns"])
    session = before["management_session_id"]
    require(text(session) and before["management_session_present"] is True
            and disconnect["management_session_id"] == session and disconnect["state"] == "absent"
            and absent["management_session_id"] == session
            and absent["state"] == "continuously_absent"
            and absent["start_ns"] == disconnect["observed_ns"]
            and absent["observed_ns"] >= commit["observed_ns"], "missing_management_disconnect")
    preload = ids(before["preloaded_job_ids"])
    released = ids(opportunity["released_job_ids"])
    still_active = ids(opportunity["active_job_ids"])
    require(released <= preload and not released & still_active
            and integer(opportunity["available_slots"]) and opportunity["available_slots"] > 0
            and integer(policy["worker_slots"]) and policy["worker_slots"] > 0
            and opportunity["available_slots"] + len(still_active) == policy["worker_slots"], "no_native_intake_opportunity")
    instance = claim["instance_id"]
    require(text(instance) and all(e["instance_id"] == instance for e in (before, opportunity, discovery, commit)), "wrong_native_instance")
    job = discovery["job_id"]
    require(text(job) and job not in preload and job not in still_active and discovery["origin"] == "native_inventory"
            and discovery["eligible"] is True and discovery["assigned"] is False
            and text(discovery["source_version"]), "not_new_native_eligible_job")
    require(claim["origin"] == "native_queue" and claim["assignment_actor"] == contract["dispatcher_id"]
            and claim["job_id"] == job and commit["job_id"] == job
            and claim["source_version"] == discovery["source_version"] == commit["source_version"], "wrong_claim_lineage")
    times = [e["observed_ns"] for e in (before, disconnect, opportunity, discovery, claim, commit)]
    require(all(a < b for a, b in zip(times, times[1:])), "intake_event_order")
    output = commit["output_sha256"]
    require(isinstance(output, str) and len(output) == 64 and all(c in "0123456789abcdef" for c in output)
            and commit["durability"] == "committed", "missing_durable_output")
    current = read(observations["current"])
    bind(current, contract, digests)
    clock(current, at_ns, contract["max_observation_age_ns"])
    for key in ("queue_observed_ns", "service_observed_ns"):
        clock({"observed_ns": current[key]}, at_ns, contract["max_observation_age_ns"])
        require(current[key] <= current["observed_ns"], "component_clock_after_current")
    require(current["observed_ns"] >= proof["observed_ns"] and text(current["instance_id"]),
            "invalid_current_instance_or_time")
    instance = current["instance_id"]
    backlog = ids(current["eligible_job_ids"])
    active = ids(current["active_job_ids"])
    state = current["state"]
    require(state in {"active", "idle", "polling", "retry", "held"}, "agent_wait_or_unknown_state")
    require(not backlog & active and len(active) <= policy["worker_slots"], "invalid_current_capacity")
    require(state != "idle" or not backlog and not active, "idle_with_eligible_backlog")
    if active:
        require(state == "active", "state_activity_mismatch")
        claims = read(current["active_claims"])
        bind(claims, contract, digests)
        clock(claims, at_ns, contract["max_observation_age_ns"])
        require(claims["observed_ns"] <= current["observed_ns"], "component_clock_after_current")
        require(claims["instance_id"] == instance and claims["origin"] == "native_queue"
                and ids(claims["job_ids"]) == active, "unbound_current_claims")
    else:
        require(state != "active", "active_without_work")
    if len(active) < policy["worker_slots"] and (backlog or not active):
        wait = read(current["continuation"])
        bind(wait, contract, digests)
        clock(wait, at_ns, contract["max_observation_age_ns"])
        require(wait["observed_ns"] <= current["observed_ns"], "component_clock_after_current")
        require(wait["instance_id"] == instance and wait["owner"] == "native_dispatcher"
                and ids(wait["affected_job_ids"]) == backlog, "unbound_continuation")
        require(integer(wait["next_check_ns"]) and at_ns <= wait["next_check_ns"]
                <= wait["observed_ns"] + policy["poll_interval_ns"], "unbounded_or_missed_native_poll")
        action = wait["action"]
        require(action == current["intake_state"] and action in {"polling", "retry", "held"}
                and (bool(backlog) or action == "polling")
                and (bool(active) or state == action or state == "idle" and not backlog and action == "polling"),
                "wrong_continuation_action")
        if backlog and action != "held":
            require(integer(current["oldest_unclaimed_eligible_ns"]) and integer(current["free_slot_since_ns"])
                    and current["oldest_unclaimed_eligible_ns"] <= current["queue_observed_ns"]
                    and current["free_slot_since_ns"] <= current["service_observed_ns"]
                    and integer(policy["max_intake_delay_ns"]) and policy["max_intake_delay_ns"] > 0
                    and 0 <= at_ns - max(current["oldest_unclaimed_eligible_ns"], current["free_slot_since_ns"]) <= policy["max_intake_delay_ns"], "eligible_backlog_stalled")
        if action == "held":
            measurement = read(wait["measurement"])
            bind(measurement, contract, digests)
            clock(measurement, at_ns, contract["max_observation_age_ns"])
            require(measurement["observed_ns"] <= wait["observed_ns"], "component_clock_after_current")
            require(ids(measurement["affected_job_ids"]) == backlog, "wrong_hold_scope")
            reason = wait["reason"]
            if reason == "budget":
                budget = policy["budgets"][wait["budget_id"]]
                require(text(budget["unit"]) and numeric(budget["limit"]) and budget["limit"] > 0
                        and measurement["budget_id"] == wait["budget_id"] and measurement["unit"] == budget["unit"]
                        and numeric(measurement["used"]) and measurement["used"] >= budget["limit"], "unsupported_budget_hold")
            elif reason == "protected_outcome":
                peer = policy["protected_outcomes"][wait["peer_id"]]
                require(text(peer["metric"]) and text(peer["unit"]) and numeric(peer["maximum"])
                        and measurement["peer_id"] == wait["peer_id"] and measurement["metric"] == peer["metric"]
                        and measurement["unit"] == peer["unit"] and numeric(measurement["value"])
                        and measurement["value"] > peer["maximum"], "unsupported_peer_hold")
            else:
                require(reason in {"access_denied", "source_unavailable"} and type(measurement["native_status"]) is int
                        and (measurement["native_status"] in {401, 403} if reason == "access_denied"
                             else 500 <= measurement["native_status"] <= 599), "unsupported_native_hold")
        elif action == "retry":
            require(wait["reason"] in {"timeout", "connection_error", "service_unavailable"}
                    and integer(wait["attempt"]) and integer(policy["retry_max_attempts"])
                    and 0 < wait["attempt"] <= policy["retry_max_attempts"]
                    and integer(wait["retry_started_ns"]) and integer(policy["retry_max_elapsed_ns"])
                    and 0 <= at_ns - wait["retry_started_ns"] <= policy["retry_max_elapsed_ns"], "unbounded_or_denied_retry")
    return {"check": "autonomous_intake", "status": "pass", "qualified_job_id": job,
            "scope": "bound_native_intake_receipts_not_authenticity_or_authorization", "state": state}
