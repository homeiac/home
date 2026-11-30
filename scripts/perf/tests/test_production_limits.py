"""Fabricated limit receipts only: no production control or higher-load trial."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import subprocess
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from production_limits import check_production_limits, pointer


def save(path, value):
    data = json.dumps(value).encode()
    path.write_bytes(data)
    return {"path": str(path), "sha256": hashlib.sha256(data).hexdigest()}


@pytest.fixture
def case(tmp_path):
    policy = {"mode": "standing", "agent_renewal_required": False, "pilot_hard_end_ns": None}
    fields = {"unit": "workers", "value": 4, "control_kind": "workers", "applies_to": "producer", "runner_kind": "runner", "capacity_scope": "incremental"}
    config = {"production": policy, "limits": {"workers": deepcopy(fields)}}
    artifacts = [{"kind": k, **save(tmp_path / k, value)} for k, value in
                 (("runner", {"code": "fixture"}), ("config", config), ("profile", {"profile": "fixture"}), ("policy", policy))]
    contract = {"version": 1, "scope": "production", "workload_id": "workload", "host_id": "host",
                "service_id": "service", "deployment_id": "deployment", "policy_id": "policy", "profile_id": "profile",
                "max_observation_age_ns": 10, "max_evidence_age_ns": 100,
                "artifacts": artifacts, "operating_policy": deepcopy(policy),
                "policy_selectors": {k: {"artifact_kind": "config", "pointer": "/production/" + k} for k in policy},
                "limits": [{"id": "workers", **fields, "selector": {"artifact_kind": "config", "pointer": "/limits/workers/value"}}]}
    digests = {a["kind"]: a["sha256"] for a in artifacts}
    common = {k: contract[k] for k in ("workload_id", "host_id", "service_id", "deployment_id", "policy_id", "profile_id")}
    common["artifact_sha256"] = digests
    current = {**deepcopy(common), "observed_ns": 100, "operating_policy": deepcopy(policy), "limits": deepcopy(config["limits"])}
    record = {**deepcopy(common), "kind": "measured_contention", "limit_id": "workers", **fields,
              "observed_ns": 100, "valid_from_ns": 1, "valid_until_ns": None}
    reservation = {"host_id": "host", "resource_unit": "cores", "peers": [{"id": "peer", "workers": 3,
                   "duty_percent": 100, "minimum_amount": 2}], "valid_from_ns": 1, "valid_until_ns": None}
    peer = {"peer_id": "peer", "metric": "latency", "metric_unit": "ms", "maximum": 20, "aggregation": "max",
            "valid_from_ns": 1, "valid_until_ns": 1000, "floor": {"workers": 3, "duty_percent": 100},
            "min_samples": 2, "max_sample_gap_ns": 10}
    source = {"host_id": "host", "workload_id": "workload", "limit_id": "workers", "unit": "workers", "observed_ns": 100,
              "runner_sha256": digests["runner"], "profile_sha256": digests["profile"], "constraint": "measured_capacity",
              "capacity": 10, "reserved": 2, "cost_per_unit": 2, "capacity_observed_ns": 100, "cost_observed_ns": 100,
              "reservation_basis": "configured_floor", "resource_unit": "cores", "cost_resource_unit": "cores",
              "cost_control_unit": "workers", "derivation": "floor_headroom",
              "reservations": [{"id": "peer", "workers": 3, "duty_percent": 100, "amount": 2, "observed_ns": 100}],
              "peer_id": "peer", "metric": "latency", "metric_unit": "ms", "cohort_sha256": "a" * 64,
              "phases": {}, "invariant_id": "native-bound", "speaker": "user", "message_id": "message-1",
              "text": "Use four workers for this producer", "value": 4, "valid_from_ns": 1, "valid_until_ns": None,
              "directive": "maximum", "physical_id": "device-1", "native_property": "driver_worker_context_max", "reported_capacity": 4,
              "bound_type": "native_hard_maximum", "property_unit": "workers", "control_kind": "workers", "applies_to": "producer", "capacity_scope": "incremental"}
    for name, setting, start, peak in (("baseline", 0, 50, 10), ("selected", 4, 65, 15), ("higher", 5, 80, 25)):
        source["phases"][name] = {"setting": setting, "start_ns": start, "end_ns": start + 10, "cohort_sha256": "a" * 64,
                                  "workers": 3, "duty_percent": 100,
                                  "samples": [{"observed_ns": start, "value": peak}, {"observed_ns": start + 10, "value": peak}]}
    source["test_source"] = save(tmp_path / "test-source", {"source": "test"})
    source["fixture"] = save(tmp_path / "fixture", {"input": "fixture"})
    results = {}
    for name, setting, outcome, exit_code in (("at_bound", 4, "holds", 0), ("above_bound", 5, "violated", 1)):
        results[name] = {"observed_ns": 99, "invariant_id": "native-bound", "setting": setting, "unit": "workers", "outcome": outcome,
                         "runner_sha256": digests["runner"], "profile_sha256": digests["profile"],
                         "test_source_sha256": source["test_source"]["sha256"], "fixture_sha256": source["fixture"]["sha256"]}
        source[name] = {"setting": setting, "exit_code": exit_code, "invariant_error": "native-bound"}
    current["user_directives"] = {"workers": "message-1"}
    current["hardware"] = {"workers": {k: source[k] for k in ("physical_id", "native_property", "reported_capacity", "property_unit", "observed_ns")}}
    return {"contract": contract, "current": current, "record": record, "source": source,
            "reservation": reservation, "peer": peer, "policy": policy, "config": config,
            "results": results, "root": tmp_path}


def inspect(case, at=105):
    root, source = case["root"], case["source"]
    source["reservation_contract"] = save(root / "reservations", case["reservation"])
    source["peer_contract"] = save(root / "peer-contract", case["peer"])
    for name, result in case["results"].items():
        source[name]["result"] = save(root / name, result)
    if "supporting_contract_sha256" not in case["current"]:
        source_key = "peer_contract" if case["record"]["kind"] == "protected_service" else "reservation_contract"
        case["current"]["supporting_contract_sha256"] = {"workers": source[source_key]["sha256"]}
    case["record"]["source"] = save(root / "source", source)
    for limit in case["contract"]["limits"]:
        limit["evidence"] = save(root / "record", case["record"])
    return check_production_limits(case["contract"], {"current": save(root / "current", case["current"])}, at)


def config_update(case):
    for kind in ("config", "policy"):
        artifact = next(a for a in case["contract"]["artifacts"] if a["kind"] == kind)
        artifact.update(save(case["root"] / kind, case[kind]))
        for record in (case["current"], case["record"]):
            record["artifact_sha256"][kind] = artifact["sha256"]


@pytest.mark.parametrize("kind", ["measured_contention", "protected_service", "correctness", "explicit_user", "hardware"])
def test_supported_typed_basis(case, kind):
    case["record"]["kind"] = kind
    assert inspect(case)["status"] == "pass"


@pytest.mark.parametrize("kind", ["correctness", "explicit_user", "hardware"])
def test_static_unchanged_basis_does_not_require_periodic_approval(case, kind):
    case["record"].update(kind=kind, observed_ns=5)
    case["source"]["observed_ns"] = 5
    for result in case["results"].values():
        result["observed_ns"] = 4
    case["contract"]["max_evidence_age_ns"] = 10
    assert inspect(case)["status"] == "pass"


@pytest.mark.parametrize("key,value,code", [
    ("version", True, "not_production_contract"), ("scope", "pilot", "not_production_contract"),
    ("host_id", "", "missing_identity"), ("max_evidence_age_ns", 0, "invalid_freshness"),
    ("max_observation_age_ns", True, "invalid_freshness"), ("limits", {}, "invalid_limit_inventory"),
])
def test_contract_failures(case, key, value, code):
    case["contract"][key] = value
    with pytest.raises(ValueError, match=code):
        inspect(case)


@pytest.mark.parametrize("key,value,code", [
    ("observed_ns", 1, "stale_or_future_evidence"), ("host_id", "other", "wrong_identity"),
    ("artifact_sha256", {}, "wrong_artifact_binding"),
    ("operating_policy", {}, "effective_policy_mismatch"), ("limits", {}, "missing_or_extra_effective_limit"),
])
def test_actual_observation_failures(case, key, value, code):
    case["current"][key] = value
    with pytest.raises(ValueError, match=code):
        inspect(case)


def test_no_silent_lower_or_hidden_extra_limits(case):
    case["current"]["limits"]["workers"]["value"] = 2
    with pytest.raises(ValueError, match="effective_limit_mismatch"):
        inspect(case)
    case["current"]["limits"]["workers"]["value"] = 4
    case["current"]["limits"]["batch"] = {"unit": "jobs", "value": 10}
    with pytest.raises(ValueError, match="missing_or_extra_effective_limit"):
        inspect(case)


def test_actual_pinned_config_not_contract_assertion(case):
    case["config"]["limits"]["workers"]["value"] = 2
    config_update(case)
    with pytest.raises(ValueError, match="effective_limit_mismatch"):
        inspect(case)
    case["current"]["limits"]["hidden_cli_cap"] = {"unit": "seconds", "value": 300}
    with pytest.raises(ValueError, match="missing_or_extra_effective_limit"):
        inspect(case)


@pytest.mark.parametrize("key,value", [("mode", "pilot"), ("agent_renewal_required", True), ("pilot_hard_end_ns", 1000)])
def test_no_chat_or_pilot_expiry(case, key, value):
    case["policy"][key] = value
    case["contract"]["operating_policy"][key] = value
    config_update(case)
    with pytest.raises(ValueError, match="agent_or_pilot_expiry_dependency"):
        inspect(case)


def test_policy_and_artifact_binding(case):
    case["config"]["production"]["mode"] = "different"
    config_update(case)
    with pytest.raises(ValueError, match="native_policy_flags"):
        inspect(case)
    case["contract"]["artifacts"].append(case["contract"]["artifacts"][0])
    with pytest.raises(ValueError, match="missing_or_duplicate_artifacts"):
        inspect(case)


@pytest.mark.parametrize("key,value,code", [
    ("unit", "", "invalid_declared_limit"), ("value", float("nan"), "invalid_declared_limit"),
    ("control_kind", "lease_expiry", "unbound_control_context"), ("runner_kind", "unlisted_runner", "unbound_control_context"),
    ("applies_to", "", "unbound_control_context"),
])
def test_control_context(case, key, value, code):
    case["contract"]["limits"][0][key] = value
    with pytest.raises(ValueError, match=code):
        inspect(case)


@pytest.mark.parametrize("key,value,code", [
    ("kind", "pilot_default", "unjustified_limit_kind"), ("value", 2, "wrong_limit_evidence"),
    ("valid_until_ns", 105, "expired_or_future_basis"), ("valid_from_ns", 101, "expired_or_future_basis"),
    ("observed_ns", 106, "expired_or_future_basis"),
])
def test_evidence_not_approval_label(case, key, value, code):
    case["record"][key] = value
    with pytest.raises(ValueError, match=code):
        inspect(case)


@pytest.mark.parametrize("key,value,code", [
    ("limit_id", "other", "wrong_source_limit"), ("unit", "bytes", "wrong_source_limit"),
    ("host_id", "other", "wrong_source_scope"), ("observed_ns", 101, "future_source_evidence"),
    ("observed_ns", 1, "stale_or_future_evidence"), ("runner_sha256", "old", "wrong_source_profile"),
    ("profile_sha256", "old", "wrong_source_profile"), ("capacity_observed_ns", 1, "stale_or_future_evidence"),
    ("reservation_basis", "observed_busy", "occupancy_is_not_reservation"),
    ("constraint", "memory_pressure", "pressure_is_not_capacity"), ("cost_per_unit", 0, "incompatible_headroom_inputs"),
    ("cost_control_unit", "bytes", "incompatible_headroom_inputs"), ("derivation", "guess", "unknown_headroom_derivation"),
    ("capacity", 12, "arbitrary_headroom_cap"), ("reserved", 1, "reservation_sum_mismatch"),
    ("reservations", [], "missing_peer_reservation"),
])
def test_measured_basis_failures(case, key, value, code):
    case["source"][key] = value
    with pytest.raises(ValueError, match=code):
        inspect(case)


def test_headroom_ratio_and_reservation_identity(case):
    case["source"]["derivation"] = "headroom_ratio"
    assert inspect(case)["status"] == "pass"
    case["reservation"]["host_id"] = "wrong"
    with pytest.raises(ValueError, match="wrong_reservation_scope"):
        inspect(case)
    case["reservation"]["host_id"] = "host"
    case["current"].pop("supporting_contract_sha256", None)
    case["reservation"]["peers"][0]["workers"] = True
    with pytest.raises(ValueError, match="invalid_reservation_contract"):
        inspect(case)
    case["reservation"]["peers"][0]["workers"] = 3
    case["current"].pop("supporting_contract_sha256", None)
    case["source"]["reservations"][0]["duty_percent"] = 50
    with pytest.raises(ValueError, match="protected_reservation_reduced"):
        inspect(case)


@pytest.mark.parametrize("key,value,code", [
    ("maximum", float("nan"), "invalid_peer_contract"), ("valid_until_ns", 105, "expired_peer_contract"),
    ("floor", {"workers": True, "duty_percent": 100}, "invalid_peer_floor"),
    ("max_sample_gap_ns", 0, "incomplete_peer_coverage"),
])
def test_peer_contract_failures(case, key, value, code):
    case["record"]["kind"] = "protected_service"
    case["peer"][key] = value
    with pytest.raises(ValueError, match=code):
        inspect(case)


def test_peer_metric_and_missing_phases(case):
    case["record"]["kind"] = "protected_service"
    case["source"]["metric_unit"] = "seconds"
    with pytest.raises(ValueError, match="peer_metric_mismatch"):
        inspect(case)
    case["source"]["metric_unit"] = "ms"
    case["source"]["phases"].pop("higher")
    with pytest.raises(ValueError, match="missing_matched_peer_phases"):
        inspect(case)


@pytest.mark.parametrize("phase,key,value,code", [
    ("selected", "setting", 2, "arbitrary_protected_cap"), ("baseline", "setting", True, "arbitrary_protected_cap"),
    ("higher", "cohort_sha256", "other", "unmatched_peer_phase"),
    ("higher", "end_ns", 91, "unmatched_peer_allocation_or_window"),
    ("higher", "workers", 4, "unmatched_peer_allocation_or_window"),
    ("selected", "start_ns", 55, "unmatched_peer_allocation_or_window"),
    ("baseline", "samples", [], "missing_peer_samples"),
    ("baseline", "samples", [{"observed_ns": 50, "value": 1}], "incomplete_peer_coverage"),
    ("baseline", "samples", [{"observed_ns": 1, "value": 1}], "invalid_peer_sample_times"),
    ("baseline", "samples", [{"observed_ns": 50, "value": float("nan")}], "invalid_peer_samples"),
    ("higher", "samples", [{"observed_ns": 80, "value": 10}, {"observed_ns": 90, "value": 10}], "no_supported_peer_boundary"),
])
def test_peer_numeric_support(case, phase, key, value, code):
    case["record"]["kind"] = "protected_service"
    case["source"]["phases"][phase][key] = value
    with pytest.raises(ValueError, match=code):
        inspect(case)


def test_peer_phase_overlap_and_protected_floor(case):
    case["record"]["kind"] = "protected_service"
    case["source"]["phases"]["selected"].update(start_ns=55, end_ns=65)
    with pytest.raises(ValueError, match="overlapping_peer_phases"):
        inspect(case)
    case["source"]["phases"]["selected"].update(start_ns=65, end_ns=75)
    for phase in case["source"]["phases"].values():
        phase["workers"] = 2
    with pytest.raises(ValueError, match="protected_floor_reduced"):
        inspect(case)


def test_correctness_is_actual_bound_test_not_log_label(case):
    case["record"]["kind"] = "correctness"
    case["source"]["invariant_id"] = ""
    with pytest.raises(ValueError, match="missing_invariant"):
        inspect(case)
    case["source"]["invariant_id"] = "native-bound"
    case["source"]["above_bound"]["exit_code"] = 0
    with pytest.raises(ValueError, match="no_supported_correctness_boundary"):
        inspect(case)
    case["source"]["above_bound"]["exit_code"] = 1
    case["results"]["above_bound"]["fixture_sha256"] = "another-fixture"
    with pytest.raises(ValueError, match="wrong_invariant_test_result"):
        inspect(case)
    case["results"]["above_bound"]["observed_ns"] = 101
    with pytest.raises(ValueError, match="future_test_result"):
        inspect(case)


def test_explicit_user_and_hardware_are_specific_not_boolean_approval(case):
    case["record"]["kind"] = "explicit_user"
    case["source"]["speaker"] = "agent"
    with pytest.raises(ValueError, match="missing_explicit_user_bound"):
        inspect(case)
    case["source"]["speaker"] = "user"
    case["source"]["valid_until_ns"] = 100
    with pytest.raises(ValueError, match="expired_user_bound"):
        inspect(case)
    case["record"]["kind"] = "hardware"
    case["source"]["bound_type"] = "observed_cpu_busy"
    with pytest.raises(ValueError, match="wrong_hardware_bound"):
        inspect(case)


def test_pointer_and_cli(case):
    assert pointer({"a/b": [{"c~d": 5}]}, "/a~1b/0/c~0d") == 5
    for selector, code in (("a", "invalid_config_pointer"), ("/a~2", "invalid_pointer_escape"),
                           ("/a/01", "invalid_array_pointer"), ("/x/y", "pointer_not_container")):
        with pytest.raises(ValueError, match=code):
            pointer({"a": [], "x": 1}, selector)
    inspect(case)
    root = case["root"]
    save(root / "contract.json", case["contract"])
    save(root / "observations.json", {"current": save(root / "current", case["current"])})
    command = [sys.executable, str(Path(__file__).resolve().parents[1] / "workload.py"), "check-production-limits",
               "--contract", str(root / "contract.json"), "--observations", str(root / "observations.json"), "--at-ns", "105"]
    result = subprocess.run(command, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["status"] == "pass"
    save(root / "observations.json", {})
    assert subprocess.run(command, capture_output=True, text=True).returncode == 2


def test_bad_cutoff_tamper_and_duplicate_inventory(case):
    with pytest.raises(ValueError, match="invalid_cutoff"):
        inspect(case, True)
    case["contract"]["limits"].append(deepcopy(case["contract"]["limits"][0]))
    with pytest.raises(ValueError, match="invalid_limit_inventory"):
        inspect(case)
    case["contract"]["limits"].pop()
    Path(case["contract"]["artifacts"][0]["path"]).write_text("changed")
    with pytest.raises(ValueError, match="artifact_digest_mismatch"):
        inspect(case)


def test_native_flags_required_without_complete_selectors(case):
    case["contract"]["policy_selectors"] = {}
    assert inspect(case)["status"] == "pass"
    case["policy"]["agent_renewal_required"] = True
    config_update(case)
    with pytest.raises(ValueError, match="native_policy_flags"):
        inspect(case)


def test_real_flat_native_config_selector(case):
    case["config"] = {"workers": 4, "production": case["policy"], "unrelated": "not a limit"}
    case["contract"]["limits"][0]["selector"]["pointer"] = "/workers"
    config_update(case)
    assert inspect(case)["status"] == "pass"
    case["contract"]["limits"][0]["selector"]["artifact_kind"] = "absent"
    with pytest.raises(ValueError, match="unknown_config_artifact"):
        inspect(case)


def test_semantic_flags_and_invalid_selector(case):
    case["contract"]["operating_policy"]["extra"] = True
    with pytest.raises(ValueError, match="invalid_operating_policy"):
        inspect(case)
    case["contract"]["operating_policy"].pop("extra")
    case["contract"]["policy_selectors"]["mode"]["artifact_kind"] = "absent"
    with pytest.raises(ValueError, match="invalid_policy_selector"):
        inspect(case)


def test_protected_phases_json_order_is_irrelevant(case):
    case["record"]["kind"] = "protected_service"
    phases = case["source"]["phases"]
    case["source"]["phases"] = {k: phases[k] for k in ("higher", "baseline", "selected")}
    assert inspect(case)["status"] == "pass"
    for name, start in (("higher", 65), ("selected", 80)):
        phase = phases[name]
        phase.update(start_ns=start, end_ns=start+10)
        phase["samples"][0]["observed_ns"] = start
        phase["samples"][1]["observed_ns"] = start+10
    assert inspect(case)["status"] == "pass"
    phases["baseline"].update(start_ns=85, end_ns=95)
    with pytest.raises(ValueError, match="baseline_not_first"):
        inspect(case)


def test_newer_component_than_wrapper_rejected(case):
    case["source"]["capacity_observed_ns"] = 101
    with pytest.raises(ValueError, match="future_component_measurement"):
        inspect(case)


def test_current_reservation_binding_and_expiry(case):
    case["current"]["supporting_contract_sha256"] = {"workers": "old"}
    with pytest.raises(ValueError, match="stale_reservation_contract"):
        inspect(case)
    case["current"].pop("supporting_contract_sha256")
    case["reservation"]["valid_until_ns"] = 100
    with pytest.raises(ValueError, match="expired_reservation_contract"):
        inspect(case)


def test_peer_contract_and_native_hardware_are_current(case):
    case["record"]["kind"] = "protected_service"
    case["current"]["supporting_contract_sha256"] = {"workers": "old"}
    with pytest.raises(ValueError, match="stale_peer_contract"):
        inspect(case)
    case["record"]["kind"] = "hardware"
    case["current"]["hardware"]["workers"]["physical_id"] = "replacement-device"
    with pytest.raises(ValueError, match="hardware_binding_changed"):
        inspect(case)


def test_start_target_is_not_user_maximum(case):
    case["record"]["kind"] = "explicit_user"
    case["source"]["directive"] = "starting_target"
    with pytest.raises(ValueError, match="not_current_user_maximum"):
        inspect(case)


def test_correctness_exit_code_is_not_boolean(case):
    case["record"]["kind"] = "correctness"
    case["source"]["at_bound"]["exit_code"] = False
    with pytest.raises(ValueError, match="no_supported_correctness_boundary"):
        inspect(case)


def set_scope(case, scope):
    case["contract"]["limits"][0]["capacity_scope"] = scope
    case["current"]["limits"]["workers"]["capacity_scope"] = scope
    case["record"]["capacity_scope"] = scope


def test_total_headroom_keeps_own_baseline(case):
    set_scope(case, "total")
    case["source"].update(capacity=10, reserved=8, baseline_units=3, own_reservation_id="peer")
    case["source"]["reservations"][0].update(amount=8, workload_id="workload")
    case["reservation"]["peers"][0]["workload_id"] = "workload"
    assert inspect(case)["status"] == "pass"  # three protected + floor((10-8)/2)=four
    case["source"]["baseline_units"] = 2
    with pytest.raises(ValueError, match="unbound_baseline_units"):
        inspect(case)
    case["source"]["baseline_units"] = -1
    with pytest.raises(ValueError, match="unbound_baseline_units"):
        inspect(case)


def test_headroom_cannot_apply_to_per_job_bound(case):
    set_scope(case, "per_job")
    with pytest.raises(ValueError, match="wrong_headroom_scope"):
        inspect(case)


def test_other_workload_baseline_cannot_inflate_total(case):
    set_scope(case, "total")
    case["source"].update(capacity=10, reserved=8, baseline_units=3, own_reservation_id="peer")
    case["source"]["reservations"][0].update(amount=8, workload_id="another-workload")
    case["reservation"]["peers"][0]["workload_id"] = "another-workload"
    with pytest.raises(ValueError, match="unbound_baseline_units"):
        inspect(case)


def test_full_selectors_do_not_hide_conflicting_native_policy(case):
    case["policy"] = {"mode": "pilot", "agent_renewal_required": True, "pilot_hard_end_ns": 300}
    config_update(case)
    with pytest.raises(ValueError, match="native_policy_flags"):
        inspect(case)


def test_honest_empty_inventory_needs_no_invented_cap(case):
    case["config"]["limits"] = {}
    config_update(case)
    case["contract"]["limits"] = []
    case["current"]["limits"] = {}
    assert inspect(case)["checked_limits"] == []
    case["current"]["limits"] = {"hidden_cli_cap": {"unit": "workers", "value": 2}}
    with pytest.raises(ValueError, match="missing_or_extra_effective_limit"):
        inspect(case)
    case["current"]["limits"] = []
    with pytest.raises(ValueError, match="missing_or_extra_effective_limit"):
        inspect(case)
