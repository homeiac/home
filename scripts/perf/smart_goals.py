"""Prerecorded SMART goals and offline, source-bound result comparison.

Exclusive registration prevents this API replacing a goal. It is not a signed
clock, immutable filesystem or authenticity proof. An independent assignment
inventory must retain the registration digest before work; native adapters own
roster completeness, first-work timing and measurement truth. Never stops jobs.
"""
import hashlib
import json
import math
import os
from pathlib import Path
import re
import time

from execution_contract import bound_file, integer


def require(condition: bool, code: str) -> None:
    """Raise a stable acceptance diagnostic."""
    if not condition:
        raise ValueError("goals:" + code)


def text(value: object) -> bool:
    """Require meaningful identifiers/reasons."""
    return isinstance(value, str) and bool(value.strip())


def numeric(value: object) -> bool:
    """Reject booleans, infinities and negative counts/measurements."""
    return type(value) in (int, float) and math.isfinite(value) and value >= 0


def read(ref: dict) -> dict:
    """Read only pinned evidence bytes."""
    return json.loads(bound_file(ref))


def pins(refs: list) -> dict:
    """Validate exact named source/test/output artifacts."""
    kinds = [r["kind"] for r in refs]
    require(bool(kinds) and all(text(k) for k in kinds) and len(kinds) == len(set(kinds)), "invalid_artifact_inventory")
    for ref in refs:
        bound_file(ref)
    return {r["kind"]: r["sha256"] for r in refs}


def metric_shape(metric: dict) -> None:
    """Freeze metric semantics instead of comparing similarly named numbers."""
    require(all(text(metric[k]) for k in ("name", "unit", "scope", "cohort", "statistic"))
            and metric["kind"] in {"gauge", "ratio", "count", "rate"}
            and metric["output_basis"] in {"measurement", "new_only", "all_unique"}, "invalid_metric")
    require((metric["kind"] in {"gauge", "ratio"}) == (metric["output_basis"] == "measurement"), "wrong_output_basis")
    require(text(metric["sampling"]["method"]) and text(metric["sampling"]["population"])
            and integer(metric["sampling"]["minimum_samples"]) and metric["sampling"]["minimum_samples"] > 0, "invalid_sampling_plan")
    if metric["kind"] == "ratio":
        require(text(metric["denominator_definition"]) and metric["scale"] in {1, 100}
                and type(metric["scale"]) is int, "invalid_ratio_definition")
    if metric["kind"] == "rate":
        require(numeric(metric["rate_period_seconds"]) and metric["rate_period_seconds"] > 0, "invalid_rate_period")


def measure(ref: dict, metric: dict, artifacts: dict, cutoff: int) -> dict:
    """Check native measurement scope, clocks, output credit and source pins."""
    record = read(ref)
    require(record["metric"] == metric and record["artifact_sha256"] == artifacts, "incomparable_metric_or_source")
    require(numeric(record["value"]) and integer(record["observed_ns"])
            and integer(record["start_ns"]) and integer(record["end_ns"])
            and 0 <= record["start_ns"] < record["end_ns"] <= record["observed_ns"] <= cutoff
            and integer(record["sample_count"]) and record["sample_count"] >= metric["sampling"]["minimum_samples"], "invalid_measurement")
    if metric["kind"] == "ratio":
        require(numeric(record["numerator"]) and numeric(record["denominator"]) and record["denominator"] > 0
                and math.isclose(record["value"], record["numerator"] / record["denominator"] * metric["scale"], rel_tol=1e-9), "ratio_denominator_mismatch")
    if metric["kind"] in {"count", "rate"}:
        new, reused = record["new_output_ids"], record["reused_output_ids"]
        require(isinstance(new, list) and isinstance(reused, list)
                and all(text(i) for i in new + reused) and len(set(new + reused)) == len(new + reused), "duplicate_or_overlap_credit")
        count = len(new) if metric["output_basis"] == "new_only" else len(new) + len(reused)
        expected = count if metric["kind"] == "count" else count * metric["rate_period_seconds"] * 1e9 / (record["end_ns"] - record["start_ns"])
        require(math.isclose(record["value"], expected, rel_tol=1e-9, abs_tol=1e-12), "replay_or_denominator_inflation")
    return record


def validate_goal(goal: dict, recorded_ns: int) -> dict:
    """Check specific, measurable, achievable, relevant and time-bound fields."""
    require(type(goal["version"]) is int and goal["version"] == 1
            and all(text(goal[k]) for k in ("id", "assignment_id", "owner", "task", "specific", "relevance"))
            and (goal["parent_assignment_id"] is None or text(goal["parent_assignment_id"])), "invalid_goal_identity")
    require(all(re.fullmatch(r"[A-Za-z0-9_-]+", goal[k]) is not None for k in ("id", "assignment_id")), "unsafe_goal_id")
    require(goal["kind"] in {"improvement", "discovery"} and integer(goal["deadline_ns"])
            and goal["deadline_ns"] > recorded_ns and goal["deadline_meaning"] == "evaluation_only", "invalid_evaluation_deadline")
    artifacts = pins(goal["artifacts"])
    require(text(goal["achievability"]["rationale"]), "missing_achievability")
    bound_file(goal["achievability"]["evidence"])
    metric_shape(goal["metric"])
    plan = goal["comparison_plan"]
    require(text(plan["method"]) and plan["window_policy"] in {"equal_duration", "declared_duration"}
            and integer(plan["after_duration_ns"]) and plan["after_duration_ns"] > 0, "missing_comparison_plan")
    baseline, target = goal["baseline"], goal["target"]
    if goal["kind"] == "discovery":
        require(baseline["state"] == "unknown" and text(baseline["reason"])
                and target == {"direction": "establish_baseline", "value": None}, "fabricated_discovery_baseline")
    else:
        require(baseline["state"] == "measured" and target["direction"] in {"increase", "decrease"}
                and numeric(target["value"]), "invalid_target_or_baseline")
        before = measure(baseline["evidence"], goal["metric"], artifacts, recorded_ns)
        require((target["value"] > before["value"] if target["direction"] == "increase" else target["value"] < before["value"]), "target_not_improvement")
        if plan["window_policy"] == "equal_duration":
            require(plan["after_duration_ns"] == before["end_ns"] - before["start_ns"], "unequal_planned_window")
    verification = goal["verification"]
    require(text(verification["method"]), "missing_verification")
    pins(verification["tests"])
    guards = goal["guardrails"]
    require(isinstance(guards, list) and bool(guards)
            and len({g["id"] for g in guards}) == len(guards), "invalid_guardrails")
    for guard in guards:
        metric_shape(guard["metric"])
        require(text(guard["id"]) and guard["direction"] in {"at_most", "at_least"}
                and numeric(guard["value"]), "invalid_guardrail")
    return artifacts


def register_goal(goal: dict, registry_dir: str) -> dict:
    """Exclusively seal a goal using this process's actual clock, never caller time."""
    registered_ns = time.time_ns()
    validate_goal(goal, registered_ns)
    registered_ns = time.time_ns()
    require(goal["deadline_ns"] > registered_ns, "invalid_evaluation_deadline")
    directory = Path(registry_dir).resolve()
    directory.mkdir(parents=True, exist_ok=True)
    data = json.dumps({"version": 1, "registered_ns": registered_ns, "goal": goal}, sort_keys=True, separators=(",", ":")).encode()
    path = directory / (goal["assignment_id"] + ".json")
    with path.open("xb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    descriptor = os.open(directory, os.O_RDONLY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)
    return {"path": str(path), "sha256": hashlib.sha256(data).hexdigest(), "registered_ns": registered_ns}


def registration(ref: dict, at_ns: int) -> dict:
    """Revalidate the frozen goal at its original recording time."""
    record = read(ref)
    require(type(record["version"]) is int and record["version"] == 1 and integer(record["registered_ns"])
            and 0 < record["registered_ns"] <= at_ns, "invalid_registration_clock")
    validate_goal(record["goal"], record["registered_ns"])
    return record


def native_seal_ns(reference: dict) -> int:
    """Original-file metadata fences retrospective writes; copied files cannot attest this."""
    stat = Path(reference["path"]).stat()
    return max(stat.st_mtime_ns, stat.st_ctime_ns)


def check_smart_goals(contract: dict, observations: dict, at_ns: int) -> dict:
    """Check all independently enumerated assignments before substantive work."""
    require(contract["version"] == 1 and type(contract["version"]) is int and integer(at_ns)
            and integer(contract["max_observation_age_ns"]) and contract["max_observation_age_ns"] > 0, "invalid_preflight")
    roster = read(observations["assignment_inventory"])
    require(roster["inventory_id"] == contract["inventory_id"] and integer(roster["observed_ns"])
            and 0 <= at_ns - roster["observed_ns"] <= contract["max_observation_age_ns"], "stale_or_wrong_inventory")
    assignments = roster["assignments"]
    names = [a["assignment_id"] for a in assignments]
    require(bool(names) and all(text(n) for n in names) and len(names) == len(set(names)), "invalid_assignment_inventory")
    registered = [(ref, registration(ref, at_ns)) for ref in observations["registrations"]]
    keys = [r["goal"]["assignment_id"] for _, r in registered]
    require(len(keys) == len(set(keys)) and set(keys) == set(names), "missing_or_extra_agent_goal")
    parents = {a["assignment_id"]: a["parent_assignment_id"] for a in assignments}
    for name in names:
        seen = set()
        while name is not None:
            require(name in parents and name not in seen, "missing_or_cyclic_parent")
            seen.add(name)
            name = parents[name]
    indexed = {r["goal"]["assignment_id"]: (ref, r) for ref, r in registered}
    assignments_by_id = {a["assignment_id"]: a for a in assignments}
    for assignment in assignments:
        ref, record = indexed[assignment["assignment_id"]]
        goal = record["goal"]
        require(all(goal[k] == assignment[k] for k in ("owner", "task", "parent_assignment_id"))
                and assignment["registration_sha256"] == ref["sha256"], "replaced_or_wrong_agent_goal")
        require(integer(assignment["registration_captured_ns"]) and max(record["registered_ns"], native_seal_ns(ref)) <= assignment["registration_captured_ns"]
                <= roster["observed_ns"], "unsealed_registration")
        parent_id = assignment["parent_assignment_id"]
        if parent_id is not None:
            parent = assignments_by_id[parent_id]
            require(parent["registration_captured_ns"] < record["registered_ns"], "parent_goal_recorded_too_late")
            if assignment["first_work"] is not None:
                require(parent["first_work"] is not None, "started_child_without_started_parent")
                parent_work, child_work = read(parent["first_work"]), read(assignment["first_work"])
                require(integer(parent_work["started_ns"]) and integer(child_work["started_ns"])
                        and parent_work["started_ns"] <= child_work["started_ns"], "parent_work_after_child")
        if assignment["first_work"] is not None:
            event = read(assignment["first_work"])
            require(all(event[k] == assignment[k] for k in ("assignment_id", "owner", "task", "parent_assignment_id"))
                    and event["artifact_sha256"] == pins(goal["artifacts"]), "wrong_first_work_binding")
            require(integer(event["started_ns"]) and max(assignment["registration_captured_ns"], native_seal_ns(ref)) < event["started_ns"]
                    <= roster["observed_ns"], "work_preceded_goal")
    return {"check": "smart_goals", "status": "pass", "assignments": names,
            "scope": "bound_prework_records_not_native_enforcement_or_roster_authenticity"}


def check_goal_result(registration_ref: dict, result_ref: dict, at_ns: int) -> dict:
    """Classify native evidence against the frozen target without moving it."""
    record = registration(registration_ref, at_ns)
    goal, result = record["goal"], read(result_ref)
    require(result["registration_sha256"] == registration_ref["sha256"] and result["goal_id"] == goal["id"], "changed_result_goal")
    prework = read(result["prework"])
    require(integer(prework["checked_ns"]) and prework["checked_ns"] <= at_ns, "invalid_prework_check_time")
    check_smart_goals(prework["contract"], prework["observations"], prework["checked_ns"])
    roster = read(prework["observations"]["assignment_inventory"])
    assignment = next((a for a in roster["assignments"] if a["assignment_id"] == goal["assignment_id"]), None)
    require(assignment is not None and assignment["registration_sha256"] == registration_ref["sha256"]
            and assignment["first_work"] is not None, "missing_result_prework_proof")
    first_work = read(assignment["first_work"])
    outputs = pins(result["output_artifacts"])
    after = measure(result["after"], goal["metric"], outputs, at_ns)
    require(after["start_ns"] >= first_work["started_ns"] > record["registered_ns"]
            and after["end_ns"] - after["start_ns"] == goal["comparison_plan"]["after_duration_ns"], "wrong_after_window")
    if goal["kind"] == "improvement":
        require(result["before"] == goal["baseline"]["evidence"], "changed_frozen_baseline")
        before = measure(goal["baseline"]["evidence"], goal["metric"], pins(goal["artifacts"]), record["registered_ns"])
        if goal["metric"]["output_basis"] == "new_only":
            require(not set(after["new_output_ids"]) & set(before["new_output_ids"] + before["reused_output_ids"]), "baseline_work_replayed_as_new")
        attained = after["value"] >= goal["target"]["value"] if goal["target"]["direction"] == "increase" else after["value"] <= goal["target"]["value"]
    else:
        require(result["before"] is None and result.get("claimed_gain") is None, "discovery_not_gain")
        attained = True
    verification = read(result["verification"])
    require(verification["goal_id"] == goal["id"] and verification["registration_sha256"] == registration_ref["sha256"]
            and verification["output_artifact_sha256"] == outputs
            and verification["test_artifact_sha256"] == pins(goal["verification"]["tests"])
            and integer(verification["executed_ns"]) and after["end_ns"] <= verification["executed_ns"] <= at_ns,
            "unexecuted_or_wrong_verification")
    require(verification["status"] in {"passed", "failed"}, "missing_verification_result")
    supplied = result["guardrails"]
    require(len(supplied) == len({g["id"] for g in supplied})
            and {g["id"] for g in supplied} == {g["id"] for g in goal["guardrails"]}, "missing_guardrail_result")
    measured = {g["id"]: g["evidence"] for g in supplied}
    failed = []
    evidence_times = [after["observed_ns"], verification["executed_ns"]]
    for guard in goal["guardrails"]:
        evidence = measure(measured[guard["id"]], guard["metric"], outputs, at_ns)
        evidence_times.append(evidence["observed_ns"])
        require(evidence["start_ns"] == after["start_ns"] and evidence["end_ns"] == after["end_ns"], "wrong_guardrail_window")
        if not (evidence["value"] <= guard["value"] if guard["direction"] == "at_most" else evidence["value"] >= guard["value"]):
            failed.append(guard["id"])
    late = max(evidence_times) > goal["deadline_ns"]
    status = "guardrail_failed" if failed else "verification_failed" if verification["status"] != "passed" else "attained_late" if attained and late else "attained" if attained else "missed"
    return {"check": "goal_result", "status": status, "goal_id": goal["id"], "target_attained": attained,
            "late": late, "failed_guardrails": failed, "scope": "bound_measurement_consistency_not_runtime_truth"}
