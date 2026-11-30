"""Review effective production limits against bound, typed supporting evidence.

This offline acceptance check neither changes a limit nor stops workers. Native
adapters must inventory CLI/environment/service/hardcoded overrides as well as the
pinned JSON configuration. Equality checks cannot prove an adapter found every
hidden control, or that arbitrary JSON is authentic measurement/user evidence.
"""
import json
import math

from execution_contract import bound_file, integer


IDENTITY = ("workload_id", "host_id", "service_id", "deployment_id", "policy_id", "profile_id")
KINDS = {"runner", "config", "profile", "policy"}
CONTROL_KINDS = {"workers", "batch_size", "transfer_rate", "input_bound", "resource_budget", "per_job_deadline"}
FIELDS = ("unit", "value", "control_kind", "applies_to", "runner_kind", "capacity_scope")


def require(condition: bool, code: str) -> None:
    """Return stable diagnostics without disclosing private evidence."""
    if not condition:
        raise ValueError("limits:" + code)


def numeric(value: object) -> bool:
    """Allow finite nonnegative numeric bounds, excluding booleans."""
    return type(value) in (int, float) and math.isfinite(value) and value >= 0


def text(value: object) -> bool:
    """Accept a nonempty identifier or unit."""
    return isinstance(value, str) and bool(value.strip())


def pointer(document: object, selector: str) -> object:
    """Resolve an RFC6901 pointer into the actual pinned JSON configuration."""
    require(isinstance(selector, str) and selector.startswith("/"), "invalid_config_pointer")
    node = document
    for raw in selector[1:].split("/"):
        require("~" not in raw.replace("~0", "").replace("~1", ""), "invalid_pointer_escape")
        key = raw.replace("~1", "/").replace("~0", "~")
        if isinstance(node, list):
            require(key.isdigit() and (key == "0" or not key.startswith("0")), "invalid_array_pointer")
            node = node[int(key)]
        else:
            require(isinstance(node, dict), "pointer_not_container")
            node = node[key]
    return node


def bind(record: dict, contract: dict, digests: dict) -> None:
    """Bind every receipt to selected host, runner, profile and operating policy."""
    require(all(record[k] == contract[k] for k in IDENTITY), "wrong_identity")
    require(record["artifact_sha256"] == digests, "wrong_artifact_binding")


def fresh(value: object, at_ns: int, age: int) -> None:
    """Do not let a fresh wrapper freshen an old measurement."""
    require(integer(value) and 0 <= at_ns - value <= age, "stale_or_future_evidence")


def setting(record: dict, expected: dict) -> None:
    """Require an exact effective value, not merely one below the cap."""
    require(set(record) == set(FIELDS) and text(record["unit"]) and numeric(record["value"])
            and record == expected, "effective_limit_mismatch")


def series(record: dict, peer: dict, start: int, end: int) -> float:
    """Check matched protected-service samples and configured worker duty."""
    floor = peer["floor"]
    require(integer(record["workers"]) and integer(record["duty_percent"])
            and record["workers"] >= floor["workers"] and floor["duty_percent"] <= record["duty_percent"] <= 100,
            "protected_floor_reduced")
    samples = record["samples"]
    require(isinstance(samples, list) and bool(samples), "missing_peer_samples")
    times = [s["observed_ns"] for s in samples]
    require(all(integer(t) and start <= t <= end for t in times)
            and len(times) == len(set(times)), "invalid_peer_sample_times")
    require(all(numeric(s["value"]) for s in samples), "invalid_peer_samples")
    gap = peer["max_sample_gap_ns"]
    require(integer(gap) and gap > 0 and integer(peer["min_samples"]) and peer["min_samples"] >= 2
            and len(samples) >= peer["min_samples"] and times == sorted(times)
            and all(b - a <= gap for a, b in zip([start] + times, times + [end])), "incomplete_peer_coverage")
    return max(s["value"] for s in samples)


def justify(record: dict, limit: dict, contract: dict, digests: dict, current: dict, at_ns: int) -> None:
    """Evaluate one exact cap's evidence, not a generic approval flag."""
    bind(record, contract, digests)
    require(record["limit_id"] == limit["id"] and record["unit"] == limit["unit"]
            and numeric(record["value"]) and all(record[k] == limit[k] for k in FIELDS), "wrong_limit_evidence")
    age = contract["max_evidence_age_ns"]
    require(integer(record["observed_ns"]) and integer(record["valid_from_ns"])
            and record["valid_from_ns"] <= record["observed_ns"] <= at_ns
            and (record["valid_until_ns"] is None or integer(record["valid_until_ns"])
                 and at_ns < record["valid_until_ns"]),
            "expired_or_future_basis")
    kind = record["kind"]
    require(kind in {"measured_contention", "protected_service", "correctness", "explicit_user", "hardware"},
            "unjustified_limit_kind")
    evidence = json.loads(bound_file(record["source"]))
    require(evidence["limit_id"] == limit["id"] and evidence["unit"] == limit["unit"], "wrong_source_limit")
    require(evidence["host_id"] == contract["host_id"]
            and evidence["workload_id"] == contract["workload_id"], "wrong_source_scope")
    require(integer(evidence["observed_ns"]) and evidence["observed_ns"] <= record["observed_ns"], "future_source_evidence")
    if kind in {"measured_contention", "protected_service"}:
        fresh(record["observed_ns"], at_ns, age)
        fresh(evidence["observed_ns"], at_ns, age)
    if kind in {"measured_contention", "protected_service", "correctness"}:
        require(evidence["runner_sha256"] == digests[limit["runner_kind"]]
                and evidence["profile_sha256"] == digests["profile"], "wrong_source_profile")
    if kind == "measured_contention":
        require(evidence["reservation_basis"] == "configured_floor", "occupancy_is_not_reservation")
        require(evidence["constraint"] == "measured_capacity", "pressure_is_not_capacity")
        for clock in ("capacity_observed_ns", "cost_observed_ns"):
            fresh(evidence[clock], at_ns, age)
            require(evidence[clock] <= evidence["observed_ns"], "future_component_measurement")
        capacity, reserved, cost = (evidence[k] for k in ("capacity", "reserved", "cost_per_unit"))
        require(all(numeric(v) for v in (capacity, reserved, cost)) and capacity >= reserved and cost > 0
                and text(evidence["resource_unit"])
                and evidence["cost_resource_unit"] == evidence["resource_unit"]
                and evidence["cost_control_unit"] == limit["unit"], "incompatible_headroom_inputs")
        reservation = json.loads(bound_file(evidence["reservation_contract"]))
        require(reservation["host_id"] == contract["host_id"]
                and reservation["resource_unit"] == evidence["resource_unit"], "wrong_reservation_scope")
        require(integer(reservation["valid_from_ns"]) and reservation["valid_from_ns"] <= at_ns
                and (reservation["valid_until_ns"] is None or integer(reservation["valid_until_ns"])
                     and at_ns < reservation["valid_until_ns"]), "expired_reservation_contract")
        require(current["supporting_contract_sha256"][limit["id"]] == evidence["reservation_contract"]["sha256"],
                "stale_reservation_contract")
        peers = reservation["peers"]
        ids = [p["id"] for p in peers]
        actual = evidence["reservations"]
        actual_ids = [p["id"] for p in actual]
        require(all(text(i) for i in ids) and len(ids) == len(set(ids))
                and len(actual_ids) == len(set(actual_ids)) and set(ids) == set(actual_ids), "missing_peer_reservation")
        indexed = {p["id"]: p for p in actual}
        total = 0
        for peer in peers:
            observed = indexed[peer["id"]]
            require(integer(peer["workers"]) and integer(peer["duty_percent"]) and peer["duty_percent"] <= 100
                    and numeric(peer["minimum_amount"]), "invalid_reservation_contract")
            fresh(observed["observed_ns"], at_ns, age)
            require(observed["observed_ns"] <= evidence["observed_ns"], "future_component_measurement")
            require(integer(observed["workers"]) and integer(observed["duty_percent"])
                    and observed["workers"] >= peer["workers"]
                    and peer["duty_percent"] <= observed["duty_percent"] <= 100
                    and numeric(observed["amount"]) and observed["amount"] >= peer["minimum_amount"],
                    "protected_reservation_reduced")
            total += observed["amount"]
        require(total == reserved, "reservation_sum_mismatch")
        require(evidence["derivation"] in {"floor_headroom", "headroom_ratio"}, "unknown_headroom_derivation")
        bound = (capacity - reserved) / cost
        if evidence["derivation"] == "floor_headroom":
            bound = math.floor(bound)
        require(limit["capacity_scope"] in {"incremental", "total"}, "wrong_headroom_scope")
        if limit["capacity_scope"] == "total":
            baseline = evidence["baseline_units"]
            own_id = evidence["own_reservation_id"]
            require(integer(baseline) and limit["control_kind"] == "workers" and own_id in indexed,
                    "unbound_baseline_units")
            own = indexed[own_id]
            declared = next(p for p in peers if p["id"] == own_id)
            require(own["workload_id"] == declared["workload_id"] == contract["workload_id"]
                    and own["workers"] == declared["workers"] == baseline
                    and own["amount"] >= baseline * cost, "unbound_baseline_units")
            bound += baseline
        require(bound == limit["value"], "arbitrary_headroom_cap")
    elif kind == "protected_service":
        peer = json.loads(bound_file(evidence["peer_contract"]))
        require(text(peer["peer_id"]) and text(peer["metric"]) and text(peer["metric_unit"])
                and numeric(peer["maximum"]) and peer["aggregation"] == "max", "invalid_peer_contract")
        require(integer(peer["valid_from_ns"]) and peer["valid_from_ns"] <= at_ns
                and (peer["valid_until_ns"] is None or integer(peer["valid_until_ns"])
                     and at_ns < peer["valid_until_ns"]), "expired_peer_contract")
        require(current["supporting_contract_sha256"][limit["id"]] == evidence["peer_contract"]["sha256"],
                "stale_peer_contract")
        require(all(evidence[k] == peer[k] for k in ("peer_id", "metric", "metric_unit")), "peer_metric_mismatch")
        require(integer(peer["floor"]["workers"]) and integer(peer["floor"]["duty_percent"])
                and peer["floor"]["duty_percent"] <= 100, "invalid_peer_floor")
        phases = evidence["phases"]
        require(set(phases) == {"baseline", "selected", "higher"}, "missing_matched_peer_phases")
        require(numeric(phases["baseline"]["setting"]) and phases["baseline"]["setting"] <= limit["value"]
                and numeric(phases["selected"]["setting"]) and phases["selected"]["setting"] == limit["value"]
                and numeric(phases["higher"]["setting"]) and phases["higher"]["setting"] > limit["value"],
                "arbitrary_protected_cap")
        outcomes = {}
        previous_end = None
        order = sorted(phases, key=lambda name: phases[name]["start_ns"])
        require(order[0] == "baseline", "baseline_not_first")
        for name in order:
            phase = phases[name]
            fresh(phase["start_ns"], at_ns, age)
            fresh(phase["end_ns"], at_ns, age)
            require(phase["end_ns"] <= evidence["observed_ns"], "future_component_measurement")
            require(phase["start_ns"] < phase["end_ns"] and phase["cohort_sha256"] == evidence["cohort_sha256"],
                    "unmatched_peer_phase")
            require(phase["end_ns"] - phase["start_ns"] == phases["baseline"]["end_ns"] - phases["baseline"]["start_ns"]
                    and phase["workers"] == phases["baseline"]["workers"]
                    and phase["duty_percent"] == phases["baseline"]["duty_percent"], "unmatched_peer_allocation_or_window")
            require(previous_end is None or previous_end <= phase["start_ns"], "overlapping_peer_phases")
            previous_end = phase["end_ns"]
            outcomes[name] = series(phase, peer, phase["start_ns"], phase["end_ns"])
        require(outcomes["baseline"] <= peer["maximum"] and outcomes["selected"] <= peer["maximum"]
                and outcomes["higher"] > peer["maximum"], "no_supported_peer_boundary")
    elif kind == "correctness":
        require(evidence["runner_sha256"] == digests[limit["runner_kind"]] and evidence["profile_sha256"] == digests["profile"],
                "wrong_correctness_profile")
        require(text(evidence["invariant_id"]), "missing_invariant")
        bound_file(evidence["test_source"])
        bound_file(evidence["fixture"])
        passed, failed = evidence["at_bound"], evidence["above_bound"]
        require(numeric(passed["setting"]) and passed["setting"] == limit["value"]
                and type(passed["exit_code"]) is int and passed["exit_code"] == 0
                and numeric(failed["setting"]) and failed["setting"] > limit["value"]
                and type(failed["exit_code"]) is int and failed["exit_code"] != 0
                and text(failed["invariant_error"]), "no_supported_correctness_boundary")
        for test, expected in ((passed, "holds"), (failed, "violated")):
            result = json.loads(bound_file(test["result"]))
            require(integer(result["observed_ns"]) and result["observed_ns"] <= evidence["observed_ns"], "future_test_result")
            require(result == {"observed_ns": result["observed_ns"],"invariant_id": evidence["invariant_id"], "setting": test["setting"],
                               "unit": limit["unit"], "outcome": expected,
                               "runner_sha256": digests[limit["runner_kind"]],
                               "profile_sha256": digests["profile"],
                               "test_source_sha256": evidence["test_source"]["sha256"],
                               "fixture_sha256": evidence["fixture"]["sha256"]}, "wrong_invariant_test_result")
    elif kind == "explicit_user":
        require(evidence["directive"] == "maximum" and evidence["control_kind"] == limit["control_kind"]
                and evidence["applies_to"] == limit["applies_to"]
                and evidence["capacity_scope"] == limit["capacity_scope"]
                and current["user_directives"][limit["id"]] == evidence["message_id"], "not_current_user_maximum")
        require(evidence["speaker"] == "user" and text(evidence["message_id"]) and text(evidence["text"])
                and numeric(evidence["value"]) and evidence["value"] == limit["value"], "missing_explicit_user_bound")
        require(integer(evidence["valid_from_ns"]) and evidence["valid_from_ns"] <= at_ns
                and (evidence["valid_until_ns"] is None or integer(evidence["valid_until_ns"])
                     and at_ns < evidence["valid_until_ns"]), "expired_user_bound")
    else:
        native = current["hardware"][limit["id"]]
        fresh(native["observed_ns"], at_ns, contract["max_observation_age_ns"])
        require(all(native[k] == evidence[k] for k in ("physical_id", "native_property", "reported_capacity", "property_unit")),
                "hardware_binding_changed")
        require(text(evidence["physical_id"]) and text(evidence["native_property"])
                and evidence["bound_type"] == "native_hard_maximum"
                and evidence["property_unit"] == limit["unit"]
                and evidence["control_kind"] == limit["control_kind"]
                and evidence["applies_to"] == limit["applies_to"]
                and evidence["capacity_scope"] == limit["capacity_scope"]
                and numeric(evidence["reported_capacity"]) and evidence["reported_capacity"] == limit["value"],
                "wrong_hardware_bound")


def check_production_limits(contract: dict, observations: dict, at_ns: int) -> dict:
    """Fail unsupported production acceptance without actuating or stopping it."""
    require(integer(at_ns) and at_ns > 0, "invalid_cutoff")
    require(type(contract.get("version")) is int and contract["version"] == 1
            and contract["scope"] == "production", "not_production_contract")
    require(all(text(contract.get(k)) for k in IDENTITY), "missing_identity")
    require(all(integer(contract[k]) and contract[k] > 0 for k in
                ("max_observation_age_ns", "max_evidence_age_ns")), "invalid_freshness")
    artifacts = contract["artifacts"]
    kinds = [a["kind"] for a in artifacts]
    require(len(kinds) == len(set(kinds)) and KINDS <= set(kinds), "missing_or_duplicate_artifacts")
    payloads = {a["kind"]: bound_file(a) for a in artifacts}
    digests = {a["kind"]: a["sha256"] for a in artifacts}
    policy = contract["operating_policy"]
    flags = {"mode", "agent_renewal_required", "pilot_hard_end_ns"}
    require(set(policy) == flags, "invalid_operating_policy")
    native_policy = json.loads(payloads["policy"])
    selectors = contract.get("policy_selectors", {})
    require(isinstance(native_policy, dict) and flags <= set(native_policy) | set(selectors)
            and all(native_policy[k] == policy[k] and type(native_policy[k]) is type(policy[k])
                    for k in flags & set(native_policy)), "missing_or_conflicting_native_policy_flags")
    for key, selector in selectors.items():
        require(key in {"mode", "agent_renewal_required", "pilot_hard_end_ns"}
                and selector["artifact_kind"] in payloads, "invalid_policy_selector")
        actual = pointer(json.loads(payloads[selector["artifact_kind"]]), selector["pointer"])
        require(actual == policy[key] and type(actual) is type(policy[key]), "config_policy_mismatch")
    require(policy["mode"] == "standing" and policy["agent_renewal_required"] is False
            and policy["pilot_hard_end_ns"] is None, "agent_or_pilot_expiry_dependency")
    current = json.loads(bound_file(observations["current"]))
    bind(current, contract, digests)
    fresh(current["observed_ns"], at_ns, contract["max_observation_age_ns"])
    require(current["operating_policy"] == policy, "effective_policy_mismatch")
    limits = contract["limits"]
    require(isinstance(limits, list), "invalid_limit_inventory")
    ids = [limit["id"] for limit in limits]
    require(all(text(k) for k in ids) and len(ids) == len(set(ids)), "invalid_limit_inventory")
    require(isinstance(current["limits"], dict) and set(current["limits"]) == set(ids), "missing_or_extra_effective_limit")
    for limit in limits:
        expected = {k: limit[k] for k in FIELDS}
        require(text(limit["unit"]) and numeric(limit["value"]), "invalid_declared_limit")
        require(limit["control_kind"] in CONTROL_KINDS and text(limit["applies_to"])
                and limit["capacity_scope"] in {"total", "incremental", "per_job"}
                and (limit["runner_kind"] == "runner" or limit["runner_kind"].endswith("_runner"))
                and limit["runner_kind"] in digests, "unbound_control_context")
        selector = limit["selector"]
        require(selector["artifact_kind"] in payloads, "unknown_config_artifact")
        actual = pointer(json.loads(payloads[selector["artifact_kind"]]), selector["pointer"])
        require(numeric(actual) and actual == limit["value"], "effective_limit_mismatch")
        setting(current["limits"][limit["id"]], expected)
        justify(json.loads(bound_file(limit["evidence"])), limit, contract, digests, current, at_ns)
    return {"check": "production_limits", "status": "pass", "at_ns": at_ns,
            "workload_id": contract["workload_id"], "checked_limits": ids,
            "scope": "bound_configuration_and_receipts_not_authorization_or_inventory_completeness"}
