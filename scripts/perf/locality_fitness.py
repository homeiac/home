"""Offline consistency checks for a source-bound locality architecture model.

This is not measurement, source-code completeness analysis or production approval.
A native adapter/reviewer must establish that the model describes the actual path.
"""
import json
import math

from execution_contract import bound_file, integer

TIERS = {"cpu_cache", "ram", "disk", "network"}
CACHES = {"cold", "warm", "mixed", "unknown"}
BANDWIDTH = {"bit/s": 1 / 8, "Mbit/s": 1e6 / 8, "Gbit/s": 1e9 / 8,
             "B/s": 1, "MiB/s": 2**20, "GiB/s": 2**30}
LATENCY = {"ns": 1e-9, "us": 1e-6, "ms": 1e-3, "s": 1}
LEVELS = ["static", "compile_type", "focused_tests", "runtime"]


def require(condition: bool, code: str) -> None:
    """Raise a stable diagnostic without exposing private artifact contents."""
    if not condition:
        raise ValueError("locality:" + code)


def text(value: object) -> bool:
    """Recognize nonempty identifiers/reasons."""
    return isinstance(value, str) and bool(value.strip())


def number(value: object) -> bool:
    """Reject booleans and nonfinite or negative quantities."""
    return type(value) in (int, float) and math.isfinite(value) and value >= 0


def read(ref: dict) -> dict:
    """Read only bytes matching their declared digest."""
    return json.loads(bound_file(ref))


def binding(record: dict, workload: str, digests: dict) -> None:
    """Keep authored evidence tied to the selected implementation generation."""
    require(record["workload_id"] == workload and record["artifact_sha256"] == digests, "wrong_binding")


def metric(value: dict, kind: str, edge: dict, workload: str, digests: dict, at_ns: int) -> None:
    """Keep origin, statistic, cache state and measurement boundary explicit."""
    require(value["unit"] in (LATENCY if kind == "latency" else BANDWIDTH), "wrong_metric_unit")
    require(value["kind"] in {"measured", "estimated", "unknown"}, "wrong_evidence_kind")
    require(value["statistic"] in {"mean", "p50", "p95", "p99", "maximum", "nominal", "unknown"}
            and value["boundary"] in {"operation", "file_read", "device_io", "link", "transfer"}, "invalid_metric_scope")
    require(value["cache_state"] == edge["cache_state"] and value["cache_layer"] == edge["cache_layer"] and value["tier"] == edge["tier"], "wrong_metric_residency")
    require(not (value["boundary"] == "device_io" and edge["cache_state"] == "warm" and edge["cache_layer"] == "page"), "warm_file_not_device_latency")
    require(text(value["applicability"]), "missing_applicability")
    if value["kind"] == "unknown":
        require(value["value"] is None and text(value["reason"]), "unknown_requires_gap")
        return
    require(number(value["value"]) and (kind == "latency" or value["value"] > 0), "invalid_metric_value")
    evidence = read(value["evidence"])
    binding(evidence, workload, digests)
    require(integer(evidence["observed_ns"]) and 0 <= evidence["observed_ns"] <= at_ns, "future_evidence")
    expected = {k: v for k, v in value.items() if k != "evidence"}
    require(evidence["metric"] == expected and evidence["edge_id"] == edge["id"], "metric_evidence_mismatch")


def check_locality_fitness(contract: dict, at_ns: int) -> dict:
    """Check static design facts without executing tests or runtime workloads."""
    require(contract["version"] == 1 and type(contract["version"]) is int
            and integer(at_ns) and at_ns >= 0 and text(contract["workload_id"]), "invalid_contract")
    artifacts = contract["artifacts"]
    kinds = [a["kind"] for a in artifacts]
    require(len(kinds) == len(set(kinds)) and {"source", "config"} <= set(kinds), "missing_selected_artifacts")
    for artifact in artifacts:
        bound_file(artifact)
    digests = {a["kind"]: a["sha256"] for a in artifacts}
    model = read(contract["model"])
    workload = contract["workload_id"]
    binding(model, workload, digests)
    tests = model["fitness_tests"]
    ids = [t["id"] for t in tests]
    require(bool(ids) and all(text(i) for i in ids) and len(ids) == len(set(ids)), "invalid_fitness_tests")
    verified = []
    verified_times = {}
    for test in tests:
        bound_file(test["artifact"])
        require(test["status"] in {"declared", "verified"} and test["level"] in LEVELS, "invalid_test_status")
        if test["status"] == "verified":
            receipt = read(test["receipt"])
            binding(receipt, workload, digests)
            require(receipt["test_id"] == test["id"] and receipt["level"] == test["level"] and receipt["test_sha256"] == test["artifact"]["sha256"]
                    and receipt["result"] == "passed" and integer(receipt["observed_ns"])
                    and integer(receipt["started_ns"]) and integer(receipt["ended_ns"])
                    and 0 <= receipt["started_ns"] <= receipt["ended_ns"] <= receipt["observed_ns"] <= at_ns, "unverified_test_receipt")
            verified.append(test["id"])
            verified_times[test["id"]] = (receipt["started_ns"], receipt["ended_ns"])
    hierarchy = model["validation_hierarchy"]
    require([h["level"] for h in hierarchy] == LEVELS, "wrong_validation_order")
    prior_verified = True
    prior_time = 0
    for level in hierarchy:
        require(level["status"] in {"declared", "verified", "not_applicable"}, "invalid_level_status")
        if level["status"] == "not_applicable":
            require(level["level"] == "compile_type" and text(level["reason"]), "invalid_not_applicable")
        elif level["status"] == "verified":
            require(prior_verified, "validation_prerequisite_unverified")
            require(bool(level["test_ids"]) and set(level["test_ids"]) <= {t["id"] for t in tests if t["id"] in verified and t["level"] == level["level"]}, "unverified_level")
            times = [verified_times[i] for i in level["test_ids"]]
            require(min(t[0] for t in times) >= prior_time, "validation_order_clock")
            prior_time = max(t[1] for t in times)
        else:
            prior_verified = False
    placement = model["placement"]
    alternatives = placement["alternatives"]
    require({a["strategy"] for a in alternatives} == {"compute_near_data", "reusable_data_near_compute"}
            and len(alternatives) == 2 and placement["selected"] in {a["strategy"] for a in alternatives}
            and text(placement["reason"]), "missing_placement_comparison")
    for alternative in alternatives:
        require(all(integer(alternative[k]) and alternative[k] >= 0 for k in ("transfer_bytes", "requests"))
                and integer(alternative["expected_reuse_count"]) and alternative["expected_reuse_count"] > 0
                and text(alternative["applicability"]), "invalid_placement_cost")
    stages = model["stages"]
    stage_ids = [s["id"] for s in stages]
    require(bool(stage_ids) and all(text(i) for i in stage_ids) and len(stage_ids) == len(set(stage_ids)), "invalid_stages")
    for stage in stages:
        require(bool(stage["fitness_test_ids"]) and set(stage["fitness_test_ids"]) <= set(ids), "missing_stage_regression")
        edges = stage["access_edges"]
        edge_ids = [e["id"] for e in edges]
        require(bool(edge_ids) and all(text(i) for i in edge_ids) and len(edge_ids) == len(set(edge_ids)), "invalid_access_edges")
        for edge in edges:
            require(edge["tier"] in TIERS and edge["cache_state"] in CACHES and edge["cache_layer"] in {"cpu", "page", "device", "application", "none", "unknown"}, "invalid_residency")
            require(all(integer(edge[k]) and edge[k] >= 0 for k in ("working_set_bytes", "payload_bytes", "request_count")), "invalid_access_size")
            require(edge["transfer_mode"] in {"local", "one_time_staging", "per_job"}
                    and integer(edge["expected_reuse_count"]) and edge["expected_reuse_count"] > 0
                    and set(edge["identity"]) == {"source_version", "profile", "operation_version"}
                    and all(text(v) for v in edge["identity"].values()), "missing_data_gravity_identity")
            if edge["transfer_mode"] == "per_job" and edge["expected_reuse_count"] > 1:
                require(text(edge["invalidation_reason"]), "repeated_transfer_without_invalidation")
                bound_file(edge["invariant"])
            if edge["transfer_mode"] == "one_time_staging":
                require(text(edge["cache_affinity"]) and integer(edge["max_retained_bytes"])
                        and edge["max_retained_bytes"] >= edge["payload_bytes"], "missing_replica_bounds")
            for name in ("latency", "bandwidth"):
                metric(edge[name], name, edge, workload, digests, at_ns)
            if "serialization" in edge:
                serial, bandwidth = edge["serialization"], edge["bandwidth"]
                require(edge["tier"] == "network" and bandwidth["boundary"] == "link"
                        and bandwidth["kind"] != "unknown" and bandwidth["statistic"] in {"nominal", "maximum"}
                        and serial["kind"] == "assumed_rate_serialization_lower_bound" and text(serial["assumption"]), "invalid_serialization_basis")
                expected = edge["payload_bytes"] / (bandwidth["value"] * BANDWIDTH[bandwidth["unit"]])
                require(number(serial["seconds"]) and math.isclose(serial["seconds"], expected, rel_tol=1e-9, abs_tol=1e-12), "serialization_math")
                if "observed_seconds" in serial:
                    require(number(serial["observed_seconds"]) and serial["observed_seconds"] >= expected
                            and type(serial["wire_bytes"]) is int and serial["wire_bytes"] == edge["payload_bytes"]
                            and serial["compression"] == "none", "incomparable_serialization_observation")
                    observation = read(serial["evidence"])
                    binding(observation, workload, digests)
                    require(observation["edge_id"] == edge["id"] and observation["serialization"] == {k: v for k, v in serial.items() if k != "evidence"}
                            and integer(observation["observed_ns"]) and 0 <= observation["observed_ns"] <= at_ns, "wrong_serialization_observation")
        repeated = stage["repeated_work"]
        require(type(repeated["occurs"]) is bool, "invalid_repetition")
        if repeated["occurs"]:
            require(repeated["operation"] in {"fetch", "decode", "full_rebuild"}
                    and set(repeated["identity"]) == {"source_version", "profile", "operation_version"}
                    and all(text(v) for v in repeated["identity"].values()), "missing_reuse_identity")
            if repeated["strategy"] == "reuse":
                require(integer(repeated["max_retained_bytes"]) and repeated["max_retained_bytes"] > 0
                        and integer(repeated["max_entries"]) and repeated["max_entries"] > 0
                        and text(repeated["invalidation"]), "unbounded_reuse")
            else:
                require(repeated["strategy"] == "invalidate" and text(repeated["reason"]), "unjustified_repeated_work")
                bound_file(repeated["invariant"])
        barrier = stage["barrier"]
        require(type(barrier["wait_all"]) is bool and type(barrier["independent_ready_work"]) is bool, "invalid_barrier")
        if barrier["wait_all"] and barrier["independent_ready_work"]:
            require(text(barrier["correctness_dependency"]), "unjustified_batch_barrier")
            bound_file(barrier["invariant"])
    return {"status": "pass", "scope": "static_design_consistency_only", "verified_test_ids": verified,
            "declared_test_ids": [i for i in ids if i not in verified], "checked_stages": stage_ids}
