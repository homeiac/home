"""Read a pinned independent overlap snapshot, without running its sampler."""

import hashlib
import json
import math
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

METRIC_NAMES = tuple("knowledge_index_video_" + name for name in (
    "pipeline_observation_available", "pipeline_observation_timestamp_seconds",
    "pipeline_observation_start_timestamp_seconds", "pipeline_overlap_seconds",
    "pipeline_cpu_evidence_available", "pipeline_overlap_peak_slots", "pipeline_new_outputs",
    "pipeline_current_observation_available", "pipeline_current_timestamp_seconds",
    "pipeline_current_items", "pipeline_current_state",
    "pipeline_current_cpu_observation_available",
))

STATES = frozenset(("reading_extent", "input_wait", "running", "stopped", "complete",
                    "closed", "draining", "starting", "ready", "source_ready",
                    "staging", "observing", "dispatching", "failed", "waiting"))


def observed_local_workers(progress: dict[str, Any]) -> int:
    """Count explicit live process observations, not unhandled logical slots."""
    workers = progress["workers"]
    if not isinstance(workers, list) or any(not isinstance(w, dict) or type(w.get("alive")) is not bool for w in workers):
        raise ValueError("worker_observation")
    count = sum(w["alive"] for w in workers)
    if progress.get("all_reaped") and count:
        raise ValueError("reaped_worker_conflict")
    return count


def live(config: dict[str, Any], consumer: dict[str, Any] | None, observed: float) -> dict[str, Any]:
    """Read aggregate native progress only; never infer readiness from job claims."""
    feeder = None
    invalid_feeder = False
    if config.get("pipeline_feeder_progress"):
        try:
            feeder = json.loads(Path(config["pipeline_feeder_progress"]).read_bytes())
        except (OSError, ValueError):
            invalid_feeder = True
    result = {}
    for component, progress, field in (("feeder", feeder, "ready_sources"), ("consumer", consumer, "active_workers")):
        item = {"reason": "invalid" if component == "feeder" and invalid_feeder else "missing"}
        if progress is not None:
            try:
                stamp = progress["observed"]
                count = observed_local_workers(progress) if component == "consumer" else progress[field]
                if type(stamp) not in (int, float) or not math.isfinite(stamp) or stamp < 0:
                    raise ValueError("clock")
                if type(count) is not int or count < 0:
                    raise ValueError("count")
                if component == "consumer" and progress.get("all_reaped") and count:
                    raise ValueError("closed_conflict")
                item = {"reason": "fresh" if 0 <= observed - stamp <= 30 else "stale", "timestamp": stamp}
                if item["reason"] == "fresh":
                    phase = progress["phase"]
                    item.update(count=count, state=phase if phase in STATES else "other")
            except (KeyError, TypeError, ValueError):
                item = {"reason": "invalid"}
        result[component] = item
    return result


def load(config: dict[str, Any]) -> dict[str, Any]:
    """Reject invalid optional evidence while preserving unrelated queue reporting."""
    if config.get('_observation_overlay_invalid'):
        return {"reason": "invalid_receipt"}
    spec = config.get("pipeline_observation")
    if spec is None:
        return {"reason": "not_configured"}
    try:
        raw = Path(spec["path"]).read_bytes()
        if hashlib.sha256(raw).hexdigest() != spec["sha256"]:
            raise ValueError("digest")
        value = json.loads(raw)
        if value["schema"] != "video.overlap.reconstructed.v1":
            raise ValueError("unsupported_schema")
        for key in ("baseline", "observed"):
            stamp = datetime.fromisoformat(value[key])
            if stamp.tzinfo is None:
                raise ValueError("unanchored_clock")
            value[key + "_seconds"] = stamp.timestamp()
        seconds = ("source_transfer_wall_s", "cold_slot_wall_s", "transfer_and_cold_slot_wall_s")
        counts = ("cold_checkpoint_slots", "peak_overlapping_cold_slot_lifetimes",
                  "new_verified_nonreplay_whole", "confirmed_new_feeder_whole", "whole_index_delta",
                  "baseline_indexed", "indexed", "bad_ranges", "remote_clock_mismatch", "ambiguous_adoptions")
        for key in seconds + counts:
            number = value[key]
            if type(number) not in (int, float) or not math.isfinite(number) or number < 0:
                raise ValueError("invalid_number")
            if key in counts and type(number) is not int:
                raise ValueError("noninteger_count")
        if any(value[key] for key in ("bad_ranges", "remote_clock_mismatch", "ambiguous_adoptions")):
            raise ValueError("unresolved_evidence")
        span = value["observed_seconds"] - value["baseline_seconds"]
        transfer, slots, overlap = (value[key] for key in seconds)
        if not span > 0 or max(transfer, slots) > span or overlap > min(transfer, slots):
            raise ValueError("interval_bounds")
        new = value["new_verified_nonreplay_whole"]
        if not (value["confirmed_new_feeder_whole"] <= new == value["whole_index_delta"]
                == value["indexed"] - value["baseline_indexed"]):
            raise ValueError("adoption_scope")
        if value["overlap_cpu_samples"] is not None or value["overlap_peak_slots_advancing_cpu_same_sample"] is not None:
            raise ValueError("unavailable_raw_cpu_evidence")
        if value["peak_overlapping_cold_slot_lifetimes"] > value["cold_checkpoint_slots"]:
            raise ValueError("slot_scope")
        return {"reason": "verified_reconstruction", "value": value}
    except (OSError, ValueError, KeyError, TypeError, OverflowError):
        return {"reason": "invalid_receipt"}


def render(observation: dict[str, Any], gauge: Callable[..., None], base: dict[str, str]) -> None:
    """Export closed facts with bounded labels; never add them to library coverage."""
    value = observation.get("value")
    gauge("pipeline_observation_available", "Optional pinned overlap snapshot; not a live worker heartbeat.",
          [({**base, "reason": observation["reason"]}, int(value is not None))])
    if value is None:
        return
    gauge("pipeline_observation_timestamp_seconds", "Closed overlap observation cutoff, not exporter heartbeat.", [(base, value["observed_seconds"])])
    gauge("pipeline_observation_start_timestamp_seconds", "Independent native baseline cutoff for the observation.", [(base, value["baseline_seconds"])])
    gauge("pipeline_overlap_seconds", "Interval unions, not additive phases or pure CPU time.", [
        ({**base, "kind": kind}, value[key]) for kind, key in (
            ("source_transfer", "source_transfer_wall_s"), ("cold_slot_lifetime", "cold_slot_wall_s"),
            ("transfer_and_cold_slot_lifetime", "transfer_and_cold_slot_wall_s"))])
    gauge("pipeline_cpu_evidence_available", "Original one-second CPU samples were not retained; unknown is not measured zero.",
          [({**base, "reason": "raw_samples_unavailable"}, 0)])
    gauge("pipeline_overlap_peak_slots", "Peak closed non-reused slot lifetimes overlapping source transfer; not pure CPU.",
          [({**base, "kind": "closed_slot_lifetime"}, value["peak_overlapping_cold_slot_lifetimes"])])
    feeder = value["confirmed_new_feeder_whole"]
    gauge("pipeline_new_outputs", "Non-replayed adoptions in this observation, already included in household totals.", [
        ({**base, "origin": "concurrent_feeder"}, feeder),
        ({**base, "origin": "previously_buffered"}, value["new_verified_nonreplay_whole"] - feeder)])


def render_live(observations: dict[str, Any], gauge: Callable[..., None], base: dict[str, str]) -> None:
    """Omit stale occupancy/readiness instead of publishing an invented zero."""
    gauge("pipeline_current_cpu_observation_available", "Native progress contract has no on-host CPU-advancement observation; active workers are distinct.",
          [({**base, "reason": "not_provided"}, 0)])
    for component in ("feeder", "consumer"):
        value = observations.get(component, {"reason": "missing"})
        labels = {**base, "component": component}
        gauge("pipeline_current_observation_available", "Native process/readiness observation freshness, independent from exporter heartbeat.",
              [({**labels, "reason": value["reason"]}, int(value["reason"] == "fresh"))])
        if "timestamp" in value:
            gauge("pipeline_current_timestamp_seconds", "Actual native feeder/consumer observation time.", [(labels, value["timestamp"])])
        if value["reason"] == "fresh":
            kind = "source_checkpoint_ready_candidates" if component == "feeder" else "active_consumer_workers"
            gauge("pipeline_current_items", "Native ready candidates or observed active workers; distinct units, never sum.",
                  [({**labels, "kind": kind}, value["count"])])
            gauge("pipeline_current_state", "Reported coordinator phase; input_wait is not a waiting-worker count.",
                  [({**labels, "state": value["state"]}, 1)])
