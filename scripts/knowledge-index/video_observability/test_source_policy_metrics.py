"""Observe native policy components without reimplementing admission arithmetic."""

import json
import hashlib
import plistlib
from pathlib import Path
from types import SimpleNamespace

import pytest

from .source_policy_metrics import collect, load, render, validate


def sample() -> dict:
    return {"observed": 100, "rolling_window_start": 0, "rolling_window_end": 100,
        "phase": "initial_activation", "activation_end": 200, "activation_remaining_bytes": 4,
        "rolling_limit_bytes": 80, "rolling_charged_bytes": 60, "rolling_reserved_bytes": 2,
        "rolling_available_bytes": 18, "effective_available_bytes": 4, "policy_available_bytes": 4,
        "lifetime_charged_bytes": 600, "lifetime_reserved_bytes": 2,
        "inherited_undated_lifetime_bytes": 20, "inherited_undated_rolling_bytes": 0,
        "configured_normal_bytes_per_second": 2, "configured_pressure_bytes_per_second": 1,
        "owner_state": "active", "operator_stop": False}


def test_activation_and_rolling_are_native_distinct_amounts() -> None:
    emitted = {}
    render(validate(sample(), 110), lambda name, help_text, rows: emitted.update({name: rows}), {})
    amounts = {(labels["window"], labels["kind"]): value for labels, value in emitted["source_policy_bytes"]}
    assert amounts["activation", "remaining"] == 4
    assert amounts["rolling", "available"] == 18
    assert amounts["rolling", "charged"] == 60  # Not backsolved from activation-limited availability.
    assert amounts["lifetime", "charged"] == 600  # Can exceed current rolling or legacy cap.
    assert emitted["source_policy_selected_rate_available"][0][1] == 0
    assert "source_policy_extent_bytes" not in emitted  # Older qualified helper lacks additive fields.


def test_standing_phase_has_no_fake_zero_activation_remaining() -> None:
    value = sample(); value.update(phase="standing", activation_remaining_bytes=None)
    emitted = {}
    render(validate(value, 110), lambda name, help_text, rows: emitted.update({name: rows}), {})
    assert not any(labels["window"] == "activation" for labels, _ in emitted["source_policy_bytes"])
    emitted = {}
    render(validate(value, 131), lambda name, help_text, rows: emitted.update({name: rows}), {})
    assert set(emitted) == {"source_policy_observation_available", "source_policy_observed_timestamp_seconds"}


@pytest.mark.parametrize("key,value", [("observed", float("nan")), ("lifetime_charged_bytes", True),
    ("rolling_available_bytes", -1), ("policy_available_bytes", 19), ("owner_state", "invented"),
    ("operator_stop", 0), ("activation_remaining_bytes", None)])
def test_bad_optional_provider_is_unavailable(tmp_path: Path, key: str, value: object) -> None:
    data = sample(); data[key] = value
    path = tmp_path / "policy.json"; path.write_text(json.dumps(data))
    assert load({"source_policy_observation": str(path)}, now=110) == {"reason": "constraint_unavailable"}
    assert load({}) == {"reason": "not_configured"}


def installed(tmp_path: Path, name: str) -> tuple[Path, Path]:
    runtime = tmp_path / "runtime"; release = runtime / "releases" / name; package = release / "scripts/cricket"; package.mkdir(parents=True)
    (package / "standing_source.py").write_text('def budget_snapshot(cfg):\n    pass\n"--budget-status"\n')
    for dependency in ("source_grants.py", "range_stage.py", "__init__.py"):
        (package / dependency).write_text('"""Fixture only; never executed."""')
    policy = release / "standing-policy.json"; policy.write_text("{}")
    config = release / "feeder-config.json"; config.write_text(json.dumps({"runtime":str(runtime),"standing_policy":str(policy),"standing_policy_sha256":hashlib.sha256(b"{}").hexdigest()}))
    plist = tmp_path / "installed-source.plist"
    plist.write_bytes(plistlib.dumps({"ProgramArguments": ["/usr/bin/python3", "-m", "cricket.feed_supervisor", "--config", str(config)],
        "WorkingDirectory": str(release), "EnvironmentVariables": {"PYTHONPATH": str(package.parent)}}))
    return plist, config


def test_only_readonly_cli_runs_and_follows_installed_generation(tmp_path: Path) -> None:
    calls = []
    def reader(args: list, **kwargs: object) -> SimpleNamespace:
        calls.append((args, kwargs)); return SimpleNamespace(stdout=json.dumps(sample()))
    for generation in ("r2", "r3"):
        plist, config = installed(tmp_path, generation)
        value = collect({"source_policy_launch_agent": str(plist)}, reader)
        assert calls[-1][0] == ["/usr/bin/python3", "-B", "-m", "cricket.standing_source", "--budget-status", str(config)]
        assert calls[-1][1]["timeout"] == 3
        assert value["native_policy_sha256"] == hashlib.sha256(b"{}").hexdigest()
    assert len(calls) == 2


def test_config_outside_installed_release_never_executes(tmp_path: Path) -> None:
    plist, _ = installed(tmp_path, "r2")
    value = plistlib.loads(plist.read_bytes()); value["ProgramArguments"][-1] = str(tmp_path / "other.json")
    plist.write_bytes(plistlib.dumps(value))
    def forbidden(*args: object, **kwargs: object) -> None:
        pytest.fail("No subprocess may execute for an unbound source config")
    assert load({"source_policy_launch_agent": str(plist)}, now=110, runner=forbidden) == {"reason": "constraint_unavailable"}


def test_owned_control_config_and_handoff_fence(tmp_path: Path) -> None:
    plist, old_config = installed(tmp_path, "r2")
    control = tmp_path / "runtime/native-control"; control.mkdir()
    current = control / "source-config.json"; current.write_bytes(old_config.read_bytes())
    value = plistlib.loads(plist.read_bytes()); value["ProgramArguments"][-1] = str(current)
    plist.write_bytes(plistlib.dumps(value))
    def reader(args: list, **kwargs: object) -> SimpleNamespace:
        assert args[-1] == str(current)
        return SimpleNamespace(stdout=json.dumps(sample()))
    assert load({"source_policy_launch_agent": str(plist)}, now=110, runner=reader)["reason"] == "fresh"
    def racing_reader(args: list, **kwargs: object) -> SimpleNamespace:
        current.write_bytes(current.read_bytes() + b" ")
        return reader(args, **kwargs)
    assert load({"source_policy_launch_agent": str(plist)}, now=110, runner=racing_reader)["reason"] == "constraint_unavailable"


def test_incomplete_plist_cannot_take_down_queue_and_eta(tmp_path: Path) -> None:
    from .report import render as render_report
    from .test_report import ReporterTests
    path = tmp_path / "incomplete.plist"
    path.write_text('<?xml version="1.0"?><plist><dict>')
    observation = load({"source_policy_launch_agent": str(path)})
    assert observation == {"reason": "constraint_unavailable"}
    data = ReporterTests().sample(tmp_path)
    data.update(source_policy=observation,
        strata={"remaining": {"short_bounded": 20}, "excluded": {}, "asof": 400},
        cycle_measurement={"start": 100, "end": 300, "cycles": 1,
            "phases": {"staging_setup": 50, "compute_readback": 40, "adoption": 10, "end_to_end": 100},
            "outputs": {"new": 7, "withheld": 2, "failed": 1, "reused": 0}})
    text = render_report(data)
    assert 'knowledge_index_video_items{' in text
    assert 'knowledge_index_video_conditional_seconds_remaining{' in text
    assert 'reason="constraint_unavailable"' in text
