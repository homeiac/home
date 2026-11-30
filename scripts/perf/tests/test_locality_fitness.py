"""Static fabricated locality facts; never benchmark or contact production."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import subprocess
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from locality_fitness import check_locality_fitness


def save(path, value):
    data = json.dumps(value).encode()
    path.write_bytes(data)
    return {"path": str(path), "sha256": hashlib.sha256(data).hexdigest()}


@pytest.fixture
def case(tmp_path):
    artifacts = [{"kind": k, **save(tmp_path / k, {"fixture": k})} for k in ("source", "config")]
    bound = {"workload_id": "fixture", "artifact_sha256": {a["kind"]: a["sha256"] for a in artifacts}}
    test = {"id": "regression", "level": "focused_tests", "status": "declared", "artifact": save(tmp_path / "test", {"test": "fixture"})}
    identity = {"source_version": "sha256:source", "profile": "profile-v1", "operation_version": "decode-v1"}
    edge = {"id": "input", "tier": "network", "cache_state": "cold", "cache_layer": "none",
            "working_set_bytes": 2**30, "payload_bytes": 2**20, "request_count": 1,
            "transfer_mode": "one_time_staging", "expected_reuse_count": 10, "identity": identity,
            "cache_affinity": "source/profile/content hash", "max_retained_bytes": 2**20}
    for name, unit, value, boundary, statistic in (("latency", "ms", 2, "operation", "p95"), ("bandwidth", "Gbit/s", 1, "link", "nominal")):
        edge[name] = {"kind": "estimated", "unit": unit, "value": value, "boundary": boundary, "statistic": statistic,
                      "tier": "network", "cache_state": "cold", "cache_layer": "none", "applicability": "synthetic source route"}
    edge["serialization"] = {"kind": "assumed_rate_serialization_lower_bound", "assumption": "at the declared link rate, ignoring overhead",
                             "seconds": 2**20 * 8 / 1e9}
    stage = {"id": "decode", "fitness_test_ids": ["regression"], "access_edges": [edge],
             "repeated_work": {"occurs": True, "operation": "decode", "identity": identity, "strategy": "reuse",
                               "max_retained_bytes": 2**30, "max_entries": 10, "invalidation": "source/profile change"},
             "barrier": {"wait_all": False, "independent_ready_work": True}}
    model = {**deepcopy(bound), "fitness_tests": [test], "stages": [stage],
             "validation_hierarchy": [{"level": k, "status": "declared"} for k in ("static", "compile_type", "focused_tests", "runtime")],
             "placement": {"selected": "reusable_data_near_compute", "reason": "source host occupied; reuse bounded replica",
                           "alternatives": [{"strategy": k, "transfer_bytes": v, "requests": r, "expected_reuse_count": 10,
                                             "applicability": "same ten decodes"} for k,v,r in (("compute_near_data", 1000, 1), ("reusable_data_near_compute", 2**20, 1))]}}
    return {"root": tmp_path, "bound": bound, "contract": {"version": 1, "workload_id": "fixture", "artifacts": artifacts},
            "model": model, "edge": edge, "stage": stage, "test": test}


def prepare(case):
    for name in ("latency", "bandwidth"):
        metric = case["edge"][name]
        record = {**deepcopy(case["bound"]), "edge_id": case["edge"]["id"], "observed_ns": 90,
                  "metric": {k: v for k,v in metric.items() if k != "evidence"}}
        metric["evidence"] = save(case["root"] / name, record)
    case["contract"]["model"] = save(case["root"] / "model", case["model"])
    return case["contract"]


def check(case):
    return check_locality_fitness(prepare(case), 100)


def test_valid_static_only(case):
    assert check(case) == {"status": "pass", "scope": "static_design_consistency_only", "verified_test_ids": [],
                           "declared_test_ids": ["regression"], "checked_stages": ["decode"]}


@pytest.mark.parametrize("section,key,value,code", [
    ("contract", "version", True, "invalid_contract"),
    ("model", "workload_id", "other", "wrong_binding"),
    ("edge", "tier", "tape", "invalid_residency"),
    ("edge", "payload_bytes", True, "invalid_access_size"),
    ("edge", "payload_bytes", -1, "invalid_access_size"),
    ("edge", "request_count", 1.5, "invalid_access_size"),
    ("edge", "identity", {}, "missing_data_gravity_identity"),
    ("edge", "expected_reuse_count", 0, "missing_data_gravity_identity"),
    ("edge", "max_retained_bytes", 1, "missing_replica_bounds"),
    ("stage", "fitness_test_ids", [], "missing_stage_regression"),
    ("stage", "access_edges", [], "invalid_access_edges"),
    ("model", "stages", [], "invalid_stages"),
    ("model", "fitness_tests", [], "invalid_fitness_tests"),
    ("test", "status", "passed", "invalid_test_status"),
])
def test_bad_shape(case, section, key, value, code):
    case[section][key] = value
    with pytest.raises(ValueError, match=code):
        check(case)

@pytest.mark.parametrize("key,value,code", [
    ("unit", "MBps", "wrong_metric_unit"), ("kind", "approved", "wrong_evidence_kind"),
    ("statistic", "typical", "invalid_metric_scope"), ("cache_state", "warm", "wrong_metric_residency"),
    ("applicability", "", "missing_applicability"), ("value", float("nan"), "invalid_metric_value")])
def test_bad_metric(case, key, value, code):
    case["edge"]["latency"][key] = value
    with pytest.raises(ValueError, match=code): check(case)


def test_unknown_and_cache_layer(case):
    case["edge"]["latency"].update(kind="unknown", value=None, reason="not measured")
    assert check(case)["status"] == "pass"
    case["edge"]["latency"]["reason"] = ""
    with pytest.raises(ValueError, match="unknown_requires_gap"): check(case)
    case["edge"].update(cache_state="warm", cache_layer="page")
    for name in ("latency", "bandwidth"): case["edge"][name].update(cache_state="warm", cache_layer="page")
    case["edge"]["latency"].update(kind="estimated", value=2, boundary="device_io")
    with pytest.raises(ValueError, match="warm_file_not_device_latency"): check(case)
    case["edge"]["cache_layer"] = "device"
    with pytest.raises(ValueError, match="wrong_metric_residency"): check(case)
    for name in ("latency", "bandwidth"): case["edge"][name]["cache_layer"] = "device"
    assert check(case)["status"] == "pass"


@pytest.mark.parametrize("unit,value", [("bit/s", 1e9), ("Mbit/s", 1000), ("Gbit/s", 1), ("B/s", 125000000), ("MiB/s", 125000000/2**20), ("GiB/s", 125000000/2**30)])
def test_decimal_bits_binary_bytes(case, unit, value):
    case["edge"]["bandwidth"].update(unit=unit, value=value)
    assert check(case)["status"] == "pass"
    case["edge"]["serialization"]["seconds"] *= 8
    with pytest.raises(ValueError, match="serialization_math"): check(case)


def test_no_percentile_mean_or_claimed_payload_measurement(case):
    contract = prepare(case)
    metric_path = Path(case["edge"]["latency"]["evidence"]["path"])
    receipt = json.loads(metric_path.read_text())
    receipt["metric"]["statistic"] = "mean"
    case["edge"]["latency"]["evidence"] = save(metric_path, receipt)
    contract["model"] = save(case["root"] / "model", case["model"])
    with pytest.raises(ValueError, match="metric_evidence_mismatch"): check_locality_fitness(contract, 100)
    case["edge"]["serialization"]["kind"] = "measured_payload_time"
    with pytest.raises(ValueError, match="invalid_serialization_basis"): check(case)


def test_observed_serialization_exact_scope(case):
    serial = case["edge"]["serialization"]
    serial.update(observed_seconds=0.01, wire_bytes=2**20, compression="none")
    observation = {**case["bound"], "edge_id": "input", "observed_ns": 90, "serialization": deepcopy(serial)}
    serial["evidence"] = save(case["root"] / "serialization", observation)
    assert check(case)["status"] == "pass"
    observation["observed_ns"] = 101
    serial["evidence"] = save(case["root"] / "serialization", observation)
    with pytest.raises(ValueError, match="wrong_serialization_observation"): check(case)
    serial["compression"] = "gzip"
    with pytest.raises(ValueError, match="incomparable_serialization_observation"): check(case)


def test_verified_receipts_do_not_upgrade_other_levels(case):
    test = case["test"]
    test["status"] = "verified"
    receipt = {**case["bound"], "test_id": test["id"], "level": "focused_tests", "test_sha256": test["artifact"]["sha256"], "result": "passed", "started_ns": 88, "ended_ns": 89, "observed_ns": 90}
    test["receipt"] = save(case["root"] / "result", receipt)
    static = {"id": "static", "level": "static", "status": "verified", "artifact": test["artifact"]}
    static["receipt"] = save(case["root"] / "static-result", {**receipt, "test_id": "static", "level": "static", "started_ns": 78, "ended_ns": 79, "observed_ns": 80})
    case["model"]["fitness_tests"].append(static)
    case["model"]["validation_hierarchy"][0].update(status="verified", test_ids=["static"])
    case["model"]["validation_hierarchy"][1].update(status="not_applicable", reason="interpreted Python; focused checks below")
    case["model"]["validation_hierarchy"][2].update(status="verified", test_ids=["regression"])
    assert check(case)["verified_test_ids"] == ["regression", "static"]
    case["model"]["validation_hierarchy"][3].update(status="verified", test_ids=["regression"])
    with pytest.raises(ValueError, match="unverified_level"): check(case)
    receipt["result"] = "failed"
    test["receipt"] = save(case["root"] / "result", receipt)
    with pytest.raises(ValueError, match="unverified_test_receipt"): check(case)


@pytest.mark.parametrize("change,code", [("order", "wrong_validation_order"), ("status", "invalid_level_status"), ("na", "invalid_not_applicable")])
def test_hierarchy(case, change, code):
    hierarchy = case["model"]["validation_hierarchy"]
    if change == "order": hierarchy.reverse()
    elif change == "status": hierarchy[0]["status"] = "done"
    else: hierarchy[0].update(status="not_applicable", reason="skip")
    with pytest.raises(ValueError, match=code): check(case)


def test_repeated_work_and_ready_barriers(case):
    repeat, barrier = case["stage"]["repeated_work"], case["stage"]["barrier"]
    repeat["max_entries"] = 0
    with pytest.raises(ValueError, match="unbounded_reuse"): check(case)
    repeat.update(strategy="invalidate", reason="source versions differ", invariant=case["test"]["artifact"])
    assert check(case)["status"] == "pass"
    repeat["reason"] = ""
    with pytest.raises(ValueError, match="unjustified_repeated_work"): check(case)
    repeat["occurs"] = False
    barrier.update(wait_all=True, correctness_dependency="")
    with pytest.raises(ValueError, match="unjustified_batch_barrier"): check(case)
    barrier.update(correctness_dependency="atomic cross-source join", invariant=case["test"]["artifact"])
    assert check(case)["status"] == "pass"
    repeat["occurs"] = "yes"
    with pytest.raises(ValueError, match="invalid_repetition"): check(case)
    repeat["occurs"] = True
    repeat["identity"] = {}
    with pytest.raises(ValueError, match="missing_reuse_identity"): check(case)
    repeat["occurs"] = False
    barrier["wait_all"] = 1
    with pytest.raises(ValueError, match="invalid_barrier"): check(case)


def test_data_gravity_repeat_and_alternatives(case):
    edge = case["edge"]
    edge.update(transfer_mode="per_job", invalidation_reason="")
    with pytest.raises(ValueError, match="repeated_transfer_without_invalidation"): check(case)
    edge.update(invalidation_reason="original revision changed", invariant=case["test"]["artifact"])
    assert check(case)["status"] == "pass"
    edge["transfer_mode"] = "local"
    assert check(case)["status"] == "pass"
    placement = case["model"]["placement"]
    placement["alternatives"][0]["requests"] = -1
    with pytest.raises(ValueError, match="invalid_placement_cost"): check(case)
    placement["alternatives"] = []
    with pytest.raises(ValueError, match="missing_placement_comparison"): check(case)


def test_evidence_binding_and_selected_artifacts(case):
    contract = prepare(case)
    metric_path = Path(case["edge"]["bandwidth"]["evidence"]["path"])
    record = json.loads(metric_path.read_text()); record["observed_ns"] = 101
    case["edge"]["bandwidth"]["evidence"] = save(metric_path, record)
    contract["model"] = save(case["root"] / "model", case["model"])
    with pytest.raises(ValueError, match="future_evidence"): check_locality_fitness(contract, 100)
    contract["artifacts"] = []
    with pytest.raises(ValueError, match="missing_selected_artifacts"): check_locality_fitness(contract, 100)


def test_cli(case):
    root = Path(__file__).resolve().parents[1]
    contract = prepare(case)
    path = case["root"] / "contract.json"; save(path, contract)
    command = [sys.executable, str(root / "workload.py"), "check-locality-fitness", "--contract", str(path), "--at-ns", "100"]
    passed = subprocess.run(command, capture_output=True, text=True)
    assert passed.returncode == 0, passed.stderr
    assert json.loads(passed.stdout)["scope"] == "static_design_consistency_only"
    contract["version"] = 2; save(path, contract)
    failed = subprocess.run(command, capture_output=True, text=True)
    assert failed.returncode == 2 and "invalid_contract" in failed.stderr


def test_no_serialization_and_hierarchy_order(case):
    del case["edge"]["serialization"]
    assert check(case)["status"] == "pass"
    case["model"]["validation_hierarchy"][3].update(status="verified", test_ids=["regression"])
    with pytest.raises(ValueError, match="validation_prerequisite_unverified"): check(case)


def test_hierarchy_execution_clock(case):
    tests = []
    for level, time in (("static", 90), ("compile_type", 80)):
        test = {"id": level, "level": level, "status": "verified", "artifact": case["test"]["artifact"]}
        test["receipt"] = save(case["root"] / (level + "-receipt"), {**case["bound"], "test_id": level, "level": level,
                              "test_sha256": test["artifact"]["sha256"], "result": "passed", "started_ns": time - 2, "ended_ns": time - 1, "observed_ns": time})
        tests.append(test)
    case["model"]["fitness_tests"].extend(tests)
    for entry in case["model"]["validation_hierarchy"][:2]: entry.update(status="verified", test_ids=[entry["level"]])
    with pytest.raises(ValueError, match="validation_order_clock"): check(case)
