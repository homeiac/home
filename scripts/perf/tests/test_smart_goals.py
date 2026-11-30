"""Disposable SMART goal fixtures; no native work, agents or production actions."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys
import time

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from smart_goals import register_goal, check_smart_goals, check_goal_result, validate_goal


def save(path, value):
    data = json.dumps(value).encode(); path.write_bytes(data)
    return {"path": str(path), "sha256": hashlib.sha256(data).hexdigest()}


@pytest.fixture
def case(tmp_path, monkeypatch):
    monkeypatch.setattr('smart_goals.time.time_ns', lambda: 100)
    monkeypatch.setattr('smart_goals.native_seal_ns', lambda ref: 100)
    artifacts = [{"kind": "source", **save(tmp_path / "source", {"code": "before"})}]
    outputs = [{"kind": "source", **save(tmp_path / "output", {"code": "after"})}]
    tests = [{"kind": "regression", **save(tmp_path / "test", {"code": "test"})}]
    metric = {"name": "tested modules", "unit": "modules", "scope": "assigned checker", "cohort": "fixture", "statistic": "count",
              "kind": "count", "output_basis": "new_only", "sampling": {"method": "full assigned scope", "population": "fixture", "minimum_samples": 1}}
    guard_metric = {"name": "production changes", "unit": "changes", "scope": "production", "cohort": "fixture", "statistic": "count",
                    "kind": "gauge", "output_basis": "measurement", "sampling": {"method": "full assigned scope", "population": "fixture", "minimum_samples": 1}}
    before = {"metric": metric, "artifact_sha256": {"source": artifacts[0]["sha256"]}, "value": 0,
              "observed_ns": 60, "start_ns": 10, "end_ns": 50, "sample_count": 1, "new_output_ids": [], "reused_output_ids": []}
    goal = {"version": 1, "id": "goal", "assignment_id": "assignment", "owner": "agent", "task": "checker",
            "parent_assignment_id": None, "specific": "Implement one tested checker", "relevance": "Prevent unmeasured completion claims",
            "kind": "improvement", "deadline_ns": 1000, "deadline_meaning": "evaluation_only", "artifacts": artifacts,
            "achievability": {"rationale": "Existing helper and fixture patterns", "evidence": tests[0]}, "metric": metric,
            "comparison_plan": {"method": "same assigned scope", "window_policy": "equal_duration", "after_duration_ns": 40},
            "baseline": {"state": "measured", "evidence": save(tmp_path / "before", before)},
            "target": {"direction": "increase", "value": 1}, "verification": {"method": "focused counterexamples", "tests": tests},
            "guardrails": [{"id": "no-prod", "metric": guard_metric, "direction": "at_most", "value": 0}]}
    return {"root": tmp_path, "goal": goal, "before": before, "outputs": outputs, "tests": tests}


def seal(case):
    return register_goal(case["goal"], str(case["root"] / "registry"))


def preflight(case, ref):
    goal = case["goal"]
    assignment = {k: goal[k] for k in ("assignment_id", "owner", "task", "parent_assignment_id")}
    event = {**assignment, "artifact_sha256": {a["kind"]: a["sha256"] for a in goal["artifacts"]}, "started_ns": 120}
    assignment.update(registration_sha256=ref["sha256"], registration_captured_ns=110, first_work=save(case["root"] / "event", event))
    roster = {"inventory_id": "native-roster", "observed_ns": 130, "assignments": [assignment]}
    return {"version": 1, "inventory_id": "native-roster", "max_observation_age_ns": 20}, roster, event


def run_preflight(case, ref, contract, roster):
    return check_smart_goals(contract, {"assignment_inventory": save(case["root"] / "roster", roster), "registrations": [ref]}, 140)


def result_case(case, ref):
    goal = case["goal"]
    output_pins = {a["kind"]: a["sha256"] for a in case["outputs"]}
    after = {"metric": goal["metric"], "artifact_sha256": output_pins, "value": 1, "observed_ns": 170,
             "start_ns": 120, "end_ns": 160, "sample_count": 1, "new_output_ids": ["module"], "reused_output_ids": []}
    verify = {"goal_id": goal["id"], "registration_sha256": ref["sha256"], "output_artifact_sha256": output_pins,
              "test_artifact_sha256": {a["kind"]: a["sha256"] for a in goal["verification"]["tests"]},
              "executed_ns": 180, "status": "passed"}
    guard = {**deepcopy(after), "metric": goal["guardrails"][0]["metric"], "value": 0}
    contract, roster, _ = preflight(case, ref)
    prework = {"checked_ns": 140, "contract": contract, "observations": {"assignment_inventory": save(case["root"] / "roster", roster), "registrations": [ref]}}
    result = {"prework": save(case["root"] / "prework", prework), "goal_id": goal["id"], "registration_sha256": ref["sha256"], "output_artifacts": case["outputs"],
              "before": goal["baseline"].get("evidence")}
    return result, after, verify, guard


def check_result(case, ref, parts, at=200):
    result, after, verify, guard = parts
    result.update(after=save(case["root"] / "after", after), verification=save(case["root"] / "verify", verify),
                  guardrails=[{"id": "no-prod", "evidence": save(case["root"] / "guard", guard)}])
    return check_goal_result(ref, save(case["root"] / "result", result), at)


def test_exclusive_registration_and_complete_preflight(case):
    ref = seal(case)
    assert ref["registered_ns"] == 100
    contract, roster, _ = preflight(case, ref)
    assert run_preflight(case, ref, contract, roster)["status"] == "pass"
    roster["assignments"][0]["first_work"] = None
    assert run_preflight(case, ref, contract, roster)["status"] == "pass"
    case["goal"]["id"] = "replacement"
    with pytest.raises(FileExistsError): seal(case)
    assert json.loads(Path(ref["path"]).read_text())["goal"]["id"] == "goal"


@pytest.mark.parametrize("key,value,code", [
    ("version", True, "invalid_goal_identity"), ("specific", "", "invalid_goal_identity"),
    ("id", "../escape", "unsafe_goal_id"), ("deadline_ns", 100, "invalid_evaluation_deadline"),
    ("deadline_meaning", "stop_worker", "invalid_evaluation_deadline"),
    ("artifacts", [], "invalid_artifact_inventory"), ("guardrails", [], "invalid_guardrails"),
])
def test_invalid_goal(case, key, value, code):
    case["goal"][key] = value
    with pytest.raises(ValueError, match=code): seal(case)

@pytest.mark.parametrize("section,key,value,code", [
    ("achievability", "rationale", "", "missing_achievability"),
    ("metric", "unit", "", "invalid_metric"),
    ("metric", "output_basis", "measurement", "wrong_output_basis"),
    ("comparison_plan", "method", "", "missing_comparison_plan"),
    ("comparison_plan", "after_duration_ns", 41, "unequal_planned_window"),
    ("baseline", "state", "unknown", "invalid_target_or_baseline"),
    ("target", "value", 0, "target_not_improvement"),
    ("verification", "method", "", "missing_verification"),
])
def test_missing_smart_fields(case, section, key, value, code):
    case["goal"][section][key] = value
    with pytest.raises(ValueError, match=code): seal(case)


def test_bad_guard_sampling_and_future_baseline(case):
    case["goal"]["guardrails"][0]["direction"] = "ignored"
    with pytest.raises(ValueError, match="invalid_guardrail"): seal(case)
    case["goal"]["guardrails"][0]["direction"] = "at_most"
    case["goal"]["metric"]["sampling"]["minimum_samples"] = 0
    with pytest.raises(ValueError, match="invalid_sampling_plan"): seal(case)
    case["goal"]["metric"]["sampling"]["minimum_samples"] = 1
    case["before"]["observed_ns"] = 101
    case["goal"]["baseline"]["evidence"] = save(case["root"] / "before", case["before"])
    with pytest.raises(ValueError, match="invalid_measurement"): seal(case)


def test_prework_counterexamples_and_parent_cycles(case, monkeypatch):
    ref = seal(case); contract, roster, event = preflight(case, ref)
    event["started_ns"] = 99
    roster["assignments"][0]["first_work"] = save(case["root"] / "event", event)
    with pytest.raises(ValueError, match="work_preceded_goal"): run_preflight(case, ref, contract, roster)
    event["started_ns"] = 120
    roster["assignments"][0]["first_work"] = save(case["root"] / "event", event)
    monkeypatch.setattr('smart_goals.native_seal_ns', lambda ref: 121)
    with pytest.raises(ValueError, match="unsealed_registration"): run_preflight(case, ref, contract, roster)
    monkeypatch.setattr('smart_goals.native_seal_ns', lambda ref: 100)
    event["owner"] = "other"
    roster["assignments"][0]["first_work"] = save(case["root"] / "event", event)
    with pytest.raises(ValueError, match="wrong_first_work_binding"): run_preflight(case, ref, contract, roster)
    roster["assignments"][0]["first_work"] = None
    roster["assignments"][0]["registration_captured_ns"] = 99
    with pytest.raises(ValueError, match="unsealed_registration"): run_preflight(case, ref, contract, roster)
    roster["assignments"][0]["registration_captured_ns"] = 110
    roster["assignments"][0]["parent_assignment_id"] = "assignment"
    with pytest.raises(ValueError, match="missing_or_cyclic_parent"): run_preflight(case, ref, contract, roster)
    roster["assignments"][0]["parent_assignment_id"] = "missing"
    with pytest.raises(ValueError, match="missing_or_cyclic_parent"): run_preflight(case, ref, contract, roster)


def test_inventory_missing_agent_replacement_and_freshness(case):
    ref = seal(case); contract, roster, _ = preflight(case, ref)
    child = {**roster["assignments"][0], "assignment_id": "child", "parent_assignment_id": "assignment"}
    roster["assignments"].append(child)
    with pytest.raises(ValueError, match="missing_or_extra_agent_goal"): run_preflight(case, ref, contract, roster)
    roster["assignments"].pop()
    roster["assignments"][0]["registration_sha256"] = "b"*64
    with pytest.raises(ValueError, match="replaced_or_wrong_agent_goal"): run_preflight(case, ref, contract, roster)
    roster["observed_ns"] = 1
    with pytest.raises(ValueError, match="stale_or_wrong_inventory"): run_preflight(case, ref, contract, roster)
    roster["observed_ns"] = 130; roster["assignments"] = []
    with pytest.raises(ValueError, match="invalid_assignment_inventory"): run_preflight(case, ref, contract, roster)
    contract["version"] = 2
    with pytest.raises(ValueError, match="invalid_preflight"): run_preflight(case, ref, contract, roster)


def test_result_attainment_miss_failure_late(case):
    ref = seal(case); parts = result_case(case, ref)
    assert check_result(case, ref, parts)["status"] == "attained"
    parts[1].update(value=0, new_output_ids=[])
    assert check_result(case, ref, parts)["status"] == "missed"
    parts[1].update(value=1, new_output_ids=["module"])
    parts[3]["value"] = 1
    assert check_result(case, ref, parts)["status"] == "guardrail_failed"
    parts[3]["value"] = 0; parts[2]["status"] = "failed"
    assert check_result(case, ref, parts)["status"] == "verification_failed"
    parts[2].update(status="passed", executed_ns=1001)
    assert check_result(case, ref, parts, at=1010)["status"] == "attained_late"


def test_result_rejects_changed_goal_baseline_and_unverified_claim(case):
    ref = seal(case); parts = result_case(case, ref)
    parts[0]["registration_sha256"] = "b"*64
    with pytest.raises(ValueError, match="changed_result_goal"): check_result(case, ref, parts)
    parts[0]["registration_sha256"] = ref["sha256"]
    parts[0]["before"] = None
    with pytest.raises(ValueError, match="changed_frozen_baseline"): check_result(case, ref, parts)
    parts[0]["before"] = case["goal"]["baseline"]["evidence"]
    parts[2]["executed_ns"] = 100
    with pytest.raises(ValueError, match="unexecuted_or_wrong_verification"): check_result(case, ref, parts)
    parts[2].update(executed_ns=180, status="declared")
    with pytest.raises(ValueError, match="missing_verification_result"): check_result(case, ref, parts)
    parts[2]["status"] = "passed"; parts[3]["start_ns"] = 119
    with pytest.raises(ValueError, match="wrong_guardrail_window"): check_result(case, ref, parts)
    parts[1]["end_ns"] = 161
    with pytest.raises(ValueError, match="wrong_after_window"): check_result(case, ref, parts)


def test_results_preserve_metric_denominator_and_replay(case):
    ref = seal(case); parts = result_case(case, ref)
    parts[1]["metric"] = {**parts[1]["metric"], "statistic": "p95"}
    with pytest.raises(ValueError, match="incomparable_metric_or_source"): check_result(case, ref, parts)
    parts[1]["metric"] = case["goal"]["metric"]
    parts[1].update(new_output_ids=[], reused_output_ids=["old"])
    with pytest.raises(ValueError, match="replay_or_denominator_inflation"): check_result(case, ref, parts)
    parts[1]["new_output_ids"] = ["old"]
    with pytest.raises(ValueError, match="duplicate_or_overlap_credit"): check_result(case, ref, parts)


def test_unknown_baseline_is_discovery_not_zero_or_gain(case):
    case["goal"].update(kind="discovery", baseline={"state": "unknown", "reason": "not measured"},
                        target={"direction": "establish_baseline", "value": None})
    ref = seal(case); parts = result_case(case, ref)
    assert check_result(case, ref, parts)["status"] == "attained"
    parts[0]["claimed_gain"] = 1
    with pytest.raises(ValueError, match="discovery_not_gain"): check_result(case, ref, parts)
    case["goal"]["target"]["value"] = 0
    with pytest.raises(ValueError, match="fabricated_discovery_baseline"): validate_goal(case["goal"], 100)


def test_decrease_ratio_and_all_unique_count(case):
    goal = case["goal"]
    goal["metric"].update(kind="ratio", output_basis="measurement", denominator_definition="all eligible cases", scale=100)
    case["before"].update(value=50, numerator=1, denominator=2)
    goal["baseline"]["evidence"] = save(case["root"] / "before", case["before"])
    goal["target"] = {"direction": "decrease", "value": 25}
    goal["guardrails"][0].update(direction="at_least", value=0)
    ref = seal(case); parts = result_case(case, ref)
    parts[1].update(value=25, numerator=1, denominator=4)
    assert check_result(case, ref, parts)["target_attained"]
    parts[1]["denominator"] = 2
    with pytest.raises(ValueError, match="ratio_denominator_mismatch"): check_result(case, ref, parts)
    goal["metric"]["scale"] = True
    with pytest.raises(ValueError, match="invalid_ratio_definition"): validate_goal(goal, 100)


def test_rate_denominator_and_sampling(case):
    goal = case["goal"]
    goal["metric"].update(kind="rate", unit="modules/s", rate_period_seconds=1, output_basis="all_unique")
    goal["target"]["value"] = 25_000_000
    goal["baseline"]["evidence"] = save(case["root"] / "before", case["before"])
    ref = seal(case); parts = result_case(case, ref)
    parts[1].update(value=25_000_000, new_output_ids=[], reused_output_ids=["module"])
    assert check_result(case, ref, parts)["status"] == "attained"
    goal["metric"]["rate_period_seconds"] = 0
    with pytest.raises(ValueError, match="invalid_rate_period"): validate_goal(goal, 100)


def test_result_needs_actual_prework_proof_and_guardrail_results(case):
    ref = seal(case); parts = result_case(case, ref)
    check_result(case, ref, parts)
    result = json.loads((case["root"] / "result").read_text())
    result["guardrails"] = []
    with pytest.raises(ValueError, match="missing_guardrail_result"):
        check_goal_result(ref, save(case["root"] / "result", result), 200)
    prework = json.loads(Path(result["prework"]["path"]).read_text())
    prework["checked_ns"] = 201
    result["prework"] = save(case["root"] / "prework", prework)
    with pytest.raises(ValueError, match="invalid_prework_check_time"):
        check_goal_result(ref, save(case["root"] / "result", result), 200)
    prework["checked_ns"] = 140
    roster = json.loads(Path(prework["observations"]["assignment_inventory"]["path"]).read_text())
    roster["assignments"][0]["first_work"] = None
    prework["observations"]["assignment_inventory"] = save(case["root"] / "roster", roster)
    result["prework"] = save(case["root"] / "prework", prework)
    with pytest.raises(ValueError, match="missing_result_prework_proof"):
        check_goal_result(ref, save(case["root"] / "result", result), 200)


def test_registration_clock_and_original_file_metadata(case, monkeypatch):
    import smart_goals
    ref = seal(case)
    record = json.loads(Path(ref["path"]).read_text()); record["registered_ns"] = 1000
    bad = save(case["root"] / "bad-registration", record)
    with pytest.raises(ValueError, match="invalid_registration_clock"):
        smart_goals.registration(bad, 200)
    monkeypatch.undo()
    assert smart_goals.native_seal_ns(ref) > 100
    case["goal"]["deadline_ns"] = time.time_ns() + 10**12
    before = time.time_ns()
    real = register_goal(case["goal"], str(case["root"] / "real-registry"))
    assert before <= real["registered_ns"] <= time.time_ns()


def test_declared_window_and_late_required_guardrail(case):
    case["goal"]["comparison_plan"]["window_policy"] = "declared_duration"
    ref = seal(case); parts = result_case(case, ref)
    parts[3]["observed_ns"] = 1001
    assert check_result(case, ref, parts, at=1010)["status"] == "attained_late"


def test_previous_output_cannot_be_rebranded_new(case):
    case["before"].update(value=1, new_output_ids=["existing"])
    case["goal"]["baseline"]["evidence"] = save(case["root"] / "before", case["before"])
    case["goal"]["target"]["value"] = 2
    ref = seal(case); parts = result_case(case, ref)
    parts[1].update(value=2, new_output_ids=["existing", "new"])
    with pytest.raises(ValueError, match="baseline_work_replayed_as_new"): check_result(case, ref, parts)


def test_cli_actual_clock_registration_preflight_and_classified_results(case, monkeypatch):
    import subprocess
    monkeypatch.undo()
    goal = case["goal"]
    goal["deadline_ns"] = time.time_ns() + 10**12
    goal_path = case["root"] / "goal.json"; save(goal_path, goal)
    cli = [sys.executable, str(Path(__file__).resolve().parents[1] / "workload.py")]
    command = cli + ["register-goal", "--goal", str(goal_path), "--registry", str(case["root"] / "actual-registry")]
    before = time.time_ns()
    registered = subprocess.run(command, capture_output=True, text=True)
    assert registered.returncode == 0, registered.stderr
    ref = json.loads(registered.stdout)
    assert before <= ref["registered_ns"] <= time.time_ns()
    assert subprocess.run(command, capture_output=True).returncode == 2
    captured = time.time_ns(); started = captured + 1
    contract, roster, event = preflight(case, ref)
    event["started_ns"] = started
    roster["observed_ns"] = started + 1
    roster["assignments"][0].update(registration_captured_ns=captured, first_work=save(case["root"] / "event", event))
    observations = {"assignment_inventory": save(case["root"] / "roster", roster), "registrations": [ref]}
    contract_path = case["root"] / "contract.json"; observations_path = case["root"] / "observations.json"
    save(contract_path, contract); save(observations_path, observations)
    preflight_command = cli + ["check-smart-goals", "--contract", str(contract_path), "--observations", str(observations_path), "--at-ns", str(started+2)]
    checked = subprocess.run(preflight_command, capture_output=True, text=True)
    assert checked.returncode == 0, checked.stderr
    child = {**roster["assignments"][0], "assignment_id": "child", "parent_assignment_id": "assignment"}
    roster["assignments"].append(child)
    observations["assignment_inventory"] = save(case["root"] / "roster", roster); save(observations_path, observations)
    assert subprocess.run(preflight_command, capture_output=True).returncode == 2
    roster["assignments"].pop()
    observations["assignment_inventory"] = save(case["root"] / "roster", roster)
    saved_prework = {"contract": contract, "observations": deepcopy(observations), "checked_ns": started+2}
    parts = result_case(case, ref)
    # result_case's convenience fixture rewrites roster/event; restore native-order fixture.
    roster["assignments"][0]["first_work"] = save(case["root"] / "event", event)
    saved_prework["observations"]["assignment_inventory"] = save(case["root"] / "roster", roster)
    parts[0]["prework"] = save(case["root"] / "cli-prework", saved_prework)
    for measurement in (parts[1], parts[3]): measurement.update(start_ns=started+3, end_ns=started+43, observed_ns=started+44)
    parts[2]["executed_ns"] = started+45
    check_result(case, ref, parts, at=started+50)
    ref_path = case["root"] / "registration-ref.json"; result_ref_path = case["root"] / "result-ref.json"
    save(ref_path, ref)
    result_ref = save(case["root"] / "result", json.loads((case["root"] / "result").read_text()))
    save(result_ref_path, result_ref)
    result_command = cli + ["check-goal-result", "--registration", str(ref_path), "--result", str(result_ref_path), "--at-ns", str(started+50)]
    passed = subprocess.run(result_command, capture_output=True, text=True)
    assert passed.returncode == 0, passed.stderr
    assert json.loads(passed.stdout)["status"] == "attained"
    parts[1].update(value=0, new_output_ids=[])
    check_result(case, ref, parts, at=started+50)
    save(result_ref_path, save(case["root"] / "result", json.loads((case["root"] / "result").read_text())))
    missed = subprocess.run(result_command, capture_output=True, text=True)
    assert missed.returncode == 2 and json.loads(missed.stdout)["status"] == "missed"
    parts[1].update(value=1, new_output_ids=["module"]); parts[3]["observed_ns"] = goal["deadline_ns"]+1
    check_result(case, ref, parts, at=goal["deadline_ns"]+2)
    save(result_ref_path, save(case["root"] / "result", json.loads((case["root"] / "result").read_text())))
    result_command[-1] = str(goal["deadline_ns"]+2)
    late = subprocess.run(result_command, capture_output=True, text=True)
    assert late.returncode == 2 and json.loads(late.stdout)["status"] == "attained_late"


def test_parent_goal_and_native_work_precede_child(case, monkeypatch):
    parent_ref = seal(case)
    contract, roster, parent_event = preflight(case, parent_ref)
    child_goal = deepcopy(case["goal"])
    child_goal.update(id="child-goal", assignment_id="child", owner="child-agent", parent_assignment_id="assignment")
    monkeypatch.setattr('smart_goals.time.time_ns', lambda: 130)
    child_ref = register_goal(child_goal, str(case["root"] / "registry"))
    child_event = {k: child_goal[k] for k in ("assignment_id", "owner", "task", "parent_assignment_id")}
    child_event.update(artifact_sha256={a["kind"]: a["sha256"] for a in child_goal["artifacts"]}, started_ns=160)
    child = {k: child_goal[k] for k in ("assignment_id", "owner", "task", "parent_assignment_id")}
    child.update(registration_sha256=child_ref["sha256"], registration_captured_ns=140,
                 first_work=save(case["root"] / "child-event", child_event))
    roster.update(observed_ns=170, assignments=[roster["assignments"][0], child])
    observations = {"registrations": [parent_ref, child_ref]}
    def run():
        observations["assignment_inventory"] = save(case["root"] / "roster", roster)
        return check_smart_goals(contract, observations, 180)
    assert run()["status"] == "pass"
    roster["assignments"][0]["first_work"] = None
    with pytest.raises(ValueError, match="started_child_without_started_parent"): run()
    parent_event["started_ns"] = 165
    roster["assignments"][0]["first_work"] = save(case["root"] / "event", parent_event)
    with pytest.raises(ValueError, match="parent_work_after_child"): run()
    parent_event["started_ns"] = 120
    roster["assignments"][0]["first_work"] = save(case["root"] / "event", parent_event)
    parent_record = json.loads(Path(parent_ref["path"]).read_text())
    parent_record["registered_ns"] = 145
    replacement_ref = save(case["root"] / "late-parent", parent_record)
    observations["registrations"][0] = replacement_ref
    roster["assignments"][0].update(registration_sha256=replacement_ref["sha256"], registration_captured_ns=150, first_work=None)
    with pytest.raises(ValueError, match="parent_goal_recorded_too_late"): run()
    observations["registrations"][0] = parent_ref
    roster["assignments"][0].update(registration_sha256=parent_ref["sha256"], registration_captured_ns=110)
    child["first_work"] = None
    assert run()["status"] == "pass"
