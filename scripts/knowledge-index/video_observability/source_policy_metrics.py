"""Observe native standing-policy arithmetic; never duplicate or enforce it."""

import hashlib
import json
import math
import os
import plistlib
import subprocess
import time
from pathlib import Path
from typing import Any
from xml.parsers.expat import ExpatError

METRIC_NAMES = tuple("knowledge_index_video_" + name for name in (
    "source_policy_observation_available", "source_policy_observed_timestamp_seconds",
    "source_policy_bytes", "source_policy_timestamp_seconds", "source_policy_window_seconds",
    "source_policy_configured_rate_bytes_per_second", "source_policy_extent_bytes",
    "source_policy_pressure_threshold_percent", "source_policy_state", "source_policy_operator_stop",
    "source_policy_selected_rate_available",
    "source_policy_detail_available",
))


def selected_source(config: dict[str, Any]) -> tuple:
    """Validate installed native source selection without running a provider."""
    plist_path = Path(config["source_policy_launch_agent"])
    plist_raw = plist_path.read_bytes()
    plist = plistlib.loads(plist_raw)
    args = plist["ProgramArguments"]
    if (not isinstance(args, list) or not args or any(type(arg) is not str for arg in args)
            or args.count("--config") != 1 or args.count("-m") != 1
            or args[args.index("-m") + 1] != "cricket.feed_supervisor"
            or not Path(args[0]).is_absolute() or not Path(args[0]).name.startswith("python")):
        raise ValueError("unexpected_source_service")
    native_config = args[args.index("--config") + 1]
    release = Path(plist["WorkingDirectory"]).resolve()
    if release.parent.name != "releases":
        raise ValueError("source_release_root")
    runtime = release.parent.parent
    config_path = Path(native_config)
    if not config_path.is_absolute() or not any(config_path.resolve().is_relative_to(root)
            for root in (release, runtime / "native-control")):
        raise ValueError("config_outside_source_runtime")
    config_raw = config_path.read_bytes()
    native = json.loads(config_raw)
    policy = Path(native["standing_policy"]).resolve()
    if (Path(native["runtime"]).resolve() != runtime or not policy.is_relative_to(runtime / "releases")
            or hashlib.sha256(policy.read_bytes()).hexdigest() != native["standing_policy_sha256"]):
        raise ValueError("source_policy_binding")
    return plist_path,plist_raw,plist,args,config_path,config_raw,native,release,runtime


def collect(config: dict[str, Any], runner: Any = subprocess.run) -> dict[str, Any]:
    """Invoke only the native budget-status reader using the installed source config.

    Follow the installed immutable source release. Optional additive fields may
    be absent on an older qualified release. Source policy, ledger and the
    LaunchAgent are never written here.
    """
    selected = selected_source(config)
    plist_path,plist_raw,plist,args,config_path,config_raw,native,release,runtime = selected
    pythonpath = plist["EnvironmentVariables"]["PYTHONPATH"]
    if type(pythonpath) is not str:
        raise ValueError("missing_source_import_path")
    roots = pythonpath.split(os.pathsep)
    if not roots or any(not r or not Path(r).is_absolute() or not Path(r).resolve().is_relative_to(release) for r in roots):
        raise ValueError("mutable_source_import_path")
    module = Path(roots[0]) / "cricket/standing_source.py"
    source = module.read_text()
    if "def budget_snapshot(" not in source or '"--budget-status"' not in source:
        raise ValueError("readonly_budget_api_missing")
    for name in ("source_grants.py", "range_stage.py", "__init__.py"):
        dependency = module.parent / name
        if not dependency.is_file() or not dependency.resolve().is_relative_to(release):
            raise ValueError("budget_dependency_missing")
    if not module.resolve().is_relative_to(release):
        raise ValueError("mutable_budget_reader")
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join(roots)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    result = runner([args[0], "-B", "-m", "cricket.standing_source", "--budget-status", str(config_path)],
                    cwd=plist.get("WorkingDirectory"), env=env, capture_output=True,
                    text=True, timeout=3, check=True)
    if len(result.stdout) > 65536:
        raise ValueError("oversized_budget_status")
    if plist_path.read_bytes() != plist_raw or config_path.read_bytes() != config_raw:
        raise ValueError("source_generation_changed")
    value = json.loads(result.stdout)
    value["native_helper_sha256"] = hashlib.sha256(module.read_bytes()).hexdigest()
    value["native_policy_sha256"] = native["standing_policy_sha256"]
    return value


def validate(value: dict[str, Any], now: float) -> dict[str, Any]:
    """Validate the wire types/bounds, preserving the native calculated amounts."""
    times = ("observed", "rolling_window_start", "rolling_window_end", "activation_end")
    for key in times:
        number = value[key]
        if type(number) not in (int, float) or not math.isfinite(number) or number < 0:
            raise ValueError("policy_clock")
    integers = ("rolling_limit_bytes", "rolling_charged_bytes", "rolling_reserved_bytes", "rolling_available_bytes",
                "lifetime_charged_bytes", "lifetime_reserved_bytes", "effective_available_bytes", "policy_available_bytes",
                "inherited_undated_lifetime_bytes", "inherited_undated_rolling_bytes",
                "configured_normal_bytes_per_second", "configured_pressure_bytes_per_second")
    for key in integers:
        if type(value[key]) is not int or not 0 <= value[key] < 2**64:
            raise ValueError("policy_bytes")
    for key in ("activation_limit_bytes", "configured_max_extent_bytes"):
        if key in value and (type(value[key]) is not int or value[key] < 0):
            raise ValueError("optional_policy_bytes")
    if "activation_start" in value:
        start = value["activation_start"]
        if type(start) not in (int, float) or not math.isfinite(start) or not 0 <= start < value["activation_end"]:
            raise ValueError("activation_start")
    remaining = value["activation_remaining_bytes"]
    if remaining is not None and (type(remaining) is not int or remaining < 0):
        raise ValueError("activation_remaining")
    if value["phase"] not in ("initial_activation", "standing"):
        raise ValueError("policy_phase")
    if (value["phase"] == "standing") != (remaining is None):
        raise ValueError("activation_phase")
    if value["owner_state"] not in ("active", "paused", "unavailable") or type(value["operator_stop"]) is not bool:
        raise ValueError("owner_state")
    if "pressure_io_full_threshold" in value:
        threshold = value["pressure_io_full_threshold"]
        if type(threshold) not in (int, float) or not math.isfinite(threshold) or not 0 <= threshold <= 100:
            raise ValueError("pressure_threshold")
    if not (value["rolling_window_start"] < value["rolling_window_end"]
            and value["policy_available_bytes"] <= value["effective_available_bytes"] <= value["rolling_available_bytes"]):
        raise ValueError("policy_bounds")
    reason = "fresh" if 0 <= now - value["observed"] <= 30 else "stale"
    return {"reason": reason, "value": value}


def load(config: dict[str, Any], now: float | None = None, runner: Any = subprocess.run) -> dict[str, Any]:
    """Optional policy failures cannot stop authoritative queue or ETA reporting."""
    if config.get('_observation_overlay_invalid'):
        return {"reason": "constraint_unavailable"}
    if not config.get("source_policy_launch_agent") and not config.get("source_policy_observation"):
        return {"reason": "not_configured"}
    try:
        if config.get("source_policy_launch_agent") and config.get("source_policy_observation"):
            raise ValueError("ambiguous_provider")
        value = (collect(config, runner) if config.get("source_policy_launch_agent")
                 else json.loads(Path(config["source_policy_observation"]).read_bytes()))
        return validate(value, time.time() if now is None else now)
    except (OSError, ValueError, KeyError, TypeError, IndexError, OverflowError, ExpatError, subprocess.SubprocessError):
        return {"reason": "constraint_unavailable"}


def render(observation: dict[str, Any], gauge: Any, base: dict[str, str]) -> None:
    """Separate current policy amounts from lifetime history and configured ceilings."""
    gauge("source_policy_observation_available", "Native standing-policy observation; reading grants no permission.",
          [({**base, "reason": observation["reason"]}, int(observation["reason"] == "fresh"))])
    value = observation.get("value")
    if value is None:
        return
    gauge("source_policy_observed_timestamp_seconds", "Actual native budget-status read time, not exporter heartbeat.", [(base, value["observed"])])
    if observation["reason"] != "fresh":
        return
    gauge("source_policy_detail_available", "Optional additive native telemetry fields; absent is unavailable, not zero.",
          [({**base, "detail": name}, int(key in value)) for name, key in (
              ("activation_limit", "activation_limit_bytes"), ("activation_start", "activation_start"),
              ("extent_limit", "configured_max_extent_bytes"), ("pressure_threshold", "pressure_io_full_threshold"))])
    amounts = [("rolling", "limit", "rolling_limit_bytes"), ("rolling", "charged", "rolling_charged_bytes"),
               ("rolling", "reserved", "rolling_reserved_bytes"), ("rolling", "available", "rolling_available_bytes"),
               ("lifetime", "charged", "lifetime_charged_bytes"), ("lifetime", "reserved", "lifetime_reserved_bytes"),
               ("effective", "available", "effective_available_bytes"),
               ("owner_gated", "available", "policy_available_bytes"),
               ("lifetime", "inherited_undated", "inherited_undated_lifetime_bytes"),
               ("rolling", "inherited_undated", "inherited_undated_rolling_bytes")]
    if "activation_limit_bytes" in value:
        amounts.append(("activation", "limit", "activation_limit_bytes"))
    if value["activation_remaining_bytes"] is not None:
        amounts.append(("activation", "remaining", "activation_remaining_bytes"))
    gauge("source_policy_bytes", "Native calculated amounts by window; lifetime bytes are not rolling usage.",
          [({**base, "window": window, "kind": kind}, value[key]) for window, kind, key in amounts])
    gauge("source_policy_timestamp_seconds", "Native activation and rolling window boundaries.",
          [({**base, "kind": key}, value[key]) for key in ("activation_start", "activation_end", "rolling_window_start", "rolling_window_end") if key in value])
    gauge("source_policy_window_seconds", "Observed trailing-window length, not a wall-clock completion estimate.",
          [(base, value["rolling_window_end"] - value["rolling_window_start"])])
    gauge("source_policy_configured_rate_bytes_per_second", "Configured normal/pressure reader ceilings, not measured or selected live rate.",
          [({**base, "kind": kind}, value[key]) for kind, key in (("normal", "configured_normal_bytes_per_second"), ("pressure", "configured_pressure_bytes_per_second"))])
    if "configured_max_extent_bytes" in value:
        gauge("source_policy_extent_bytes", "Configured maximum extent size, not bytes currently in flight.", [(base, value["configured_max_extent_bytes"])])
    if "pressure_io_full_threshold" in value:
        gauge("source_policy_pressure_threshold_percent", "Configured source IO-full pressure threshold; not observed host PSI.", [(base, value["pressure_io_full_threshold"])])
    gauge("source_policy_state", "Configured policy phase and owner switch; not computational progress or complete admission.",
          [({**base, "phase": value["phase"], "owner_state": value["owner_state"]}, 1)])
    gauge("source_policy_operator_stop", "Observed source-owner STOP file state; reporting never changes it.", [(base, int(value["operator_stop"]))])
    gauge("source_policy_selected_rate_available", "No on-host selected instantaneous rate observation in this policy receipt.", [(base, 0)])
