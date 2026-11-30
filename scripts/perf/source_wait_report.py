"""Offline source-wait accounting; no collection, scheduling, rates or ETA.

Input v1: clock_id, window {start_ns,end_ns}, intervals, costs, events,
optional counters. Each observation has a stable id and evidence_ref. Intervals
have category/start_ns/end_ns/clock_id; either missing bound stays unknown.
Costs have category/seconds/unit (worker_seconds or unplaced_wall_seconds).
Events have kind/at_ns/clock_id. Counters have stream/value/at_ns/clock_id;
resets are reported, never repaired or interpreted as new transfer bytes.

All positioned observations must use the declared common clock. Exporters must
first map foreign clocks with evidence; monotonic durations alone cannot be
positioned. Administrative intervals require explicit evidence, not subtraction.
The exclusive timeline partitions category unions, so nested envelopes and
parallel workers cannot inflate wall time. Per-category unions are NOT additive.

Optional video_runs contains supplied objects only: id, progress, input_ledger,
receipts (attempt -> supervisor receipt), transfers ([{id,receipt}]). It adapts
existing video receipts conservatively; it never follows their filesystem paths.
Invoke: python source_wait_report.py supplied-receipts.json
"""

import hashlib
import json
import math
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

from completion_objective import number, require

CATEGORIES = (
    "lock_wait", "admission_wait", "active_transfer", "transfer_and_validation",
    "source_helper_composite", "composite_staging_setup", "compute_readback",
    "adoption", "administrative_idle", "guard_hold",
)


def _stamp(value: object) -> bool:
    return type(value) is int and value >= 0


def _rows(rows: list[dict]) -> list[dict]:
    """Collapse identical replay receipts, reject conflicting stable identities."""
    require(isinstance(rows, list), "observations must be a list")
    seen = {}
    for row in rows:
        require(isinstance(row, dict), "invalid observation")
        require(all(isinstance(row.get(k), str) and row[k] for k in ("id", "evidence_ref")),
                "stable identity and evidence reference required")
        key = row["id"]
        require(key not in seen or seen[key] == row, "conflicting receipt identity")
        seen[key] = row
    return [seen[key] for key in sorted(seen)]


def _ns(value: object) -> int | None:
    """Convert saved epoch seconds without importing a live clock."""
    if value is None:
        return None
    require(number(value), "invalid saved timestamp")
    return int(Decimal(str(value)) * 1_000_000_000)


def adapt_video_receipts(envelope: dict) -> dict:
    """Add conservative timings from explicitly supplied video receipt objects.

    Transfer start/end includes SSH and local hash verification. Remote header
    seconds has no absolute anchor: retained as an unplaced duration only.
    A failed staging envelope includes failure cleanup, never active transfer.
    """
    result = {k: v for k, v in envelope.items() if k != "video_runs"}
    for key in ("intervals", "costs", "events", "counters"):
        result[key] = list(envelope.get(key, []))
    missing = list(envelope.get("missing_instrumentation", []))
    clock = envelope.get("clock_id")

    def interval(key: str, category: str, start: object, end: object) -> None:
        result["intervals"].append({"id": key, "evidence_ref": key,
                                    "category": category, "clock_id": clock,
                                    "start_ns": _ns(start), "end_ns": _ns(end)})

    for run in envelope.get("video_runs", []):
        require(isinstance(run.get("id"), str) and run["id"], "video run identity required")
        prefix = run["id"]
        progress = run.get("progress", {})
        for batch in progress.get("batches", []):
            require(isinstance(batch.get("attempt"), str) and batch["attempt"],
                    "video attempt identity required")
            key = prefix + "/" + batch["attempt"]
            receipt = run.get("receipts", {}).get(batch["attempt"], {})
            # Missing supervisor receipts must not convert the entire attempt
            # into staging unless the saved batch explicitly remained staging.
            stage_end = receipt.get("started")
            if stage_end is None and batch.get("state") == "staging":
                stage_end = batch.get("released")
            interval(key + "/staging", "composite_staging_setup", batch.get("started"), stage_end)
            interval(key + "/compute", "compute_readback", receipt.get("started"), receipt.get("ended"))
            if batch.get("state") == "adopted":
                interval(key + "/adoption", "adoption", receipt.get("ended"), batch.get("ended"))
        for charge in run.get("input_ledger", {}).get("records", []):
            # Cumulative ledgers may carry the same charge across generations.
            # Stable start identity deduplicates copies and rejects conflicting
            # timing snapshots; callers must supply one finalized observation.
            selected = {k: charge.get(k) for k in ("asset", "started")}
            digest = hashlib.sha256(json.dumps(selected, sort_keys=True, allow_nan=False).encode()).hexdigest()
            interval("charge/" + digest, "source_helper_composite", charge.get("started"), charge.get("ended"))
        for transfer in run.get("transfers", []):
            require(isinstance(transfer.get("id"), str) and transfer["id"], "transfer identity required")
            key, receipt = transfer["id"], transfer["receipt"]
            interval(key + "/transfer", "transfer_and_validation", receipt.get("start"), receipt.get("end"))
            seconds = receipt.get("header", {}).get("seconds")
            if seconds is not None:
                result["costs"].append({"id": key + "/stream", "evidence_ref": key,
                                        "category": "paced_remote_stream", "seconds": seconds,
                                        "unit": "unplaced_wall_seconds"})
        missing.extend([
            "video: lock_requested/acquired/released timestamps are absent from legacy receipts",
            "video: admission_requested/admitted timestamps are absent from legacy receipts",
            "video: remote first/last byte clock mapping is absent; stream seconds include pacing",
            "video: guard observation/stop/recovery decision need explicit events and intervals",
            "video: renewal request/decision, backlog and contender evidence needed to classify administrative idle",
        ])
    result["missing_instrumentation"] = sorted(set(missing))
    return result


def summarize(envelope: dict) -> dict:
    """Partition supplied timing evidence without causal or capacity promotion."""
    require(isinstance(envelope, dict) and type(envelope.get("version")) is int
            and envelope["version"] == 1, "unsupported timing envelope")
    data = adapt_video_receipts(envelope)
    clock = data.get("clock_id")
    require(isinstance(clock, str) and clock, "common clock required")
    window = data.get("window", {})
    start, end = window.get("start_ns"), window.get("end_ns")
    require(_stamp(start) and _stamp(end) and start < end, "invalid report window")
    intervals = _rows(data["intervals"])
    missing = set(data.get("missing_instrumentation", []))
    points = defaultdict(list)
    points[start] = []
    points[end] = []
    observed, unknown = set(), []
    for row in intervals:
        category = row.get("category")
        require(category in CATEGORIES, "unsupported interval category")
        require(row.get("clock_id") == clock, "unmapped interval clock")
        a, b = row.get("start_ns"), row.get("end_ns")
        require((a is None or _stamp(a)) and (b is None or _stamp(b)), "invalid interval bound")
        if a is None or b is None:
            unknown.append(row["id"])
            missing.add(category + ": missing closed interval bounds")
            continue
        require(a <= b, "reversed interval or clock reset")
        a, b = max(a, start), min(b, end)
        if a > b:
            continue
        observed.add(category)
        if a < b:
            points[a].append((category, 1))
            points[b].append((category, -1))
    active, by_category, by_set = defaultdict(int), defaultdict(int), defaultdict(int)
    timeline = []
    ordered = sorted(points)
    for index, at in enumerate(ordered[:-1]):
        for category, delta in points[at]:
            active[category] += delta
        stop = ordered[index + 1]
        categories = tuple(sorted(k for k, v in active.items() if v > 0))
        duration = stop - at
        by_set[categories] += duration
        for category in categories:
            by_category[category] += duration
        timeline.append({"start_ns": at, "end_ns": stop, "categories": list(categories)})
    for category in CATEGORIES:
        if category not in observed:
            missing.add(category + ": no closed observation in report window")
    costs = defaultdict(list)
    for row in _rows(data["costs"]):
        require(isinstance(row.get("category"), str) and row["category"], "cost category required")
        require(row.get("unit") in {"worker_seconds", "unplaced_wall_seconds"}
                and number(row.get("seconds")), "invalid duration cost")
        costs[row["unit"], row["category"]].append(row["seconds"])
    # These durations are deliberately not clipped/prorated or unioned: the
    # producer supplied no placement. Their scope is supplied receipts, not window.
    totals = []
    for (unit, category), values in sorted(costs.items()):
        total = math.fsum(values)
        require(number(total), "duration sum overflow")
        totals.append({"category": category, "unit": unit, "seconds": total})
    events = []
    for row in _rows(data["events"]):
        require(row.get("clock_id") == clock and _stamp(row.get("at_ns")), "unmapped event timestamp")
        require(isinstance(row.get("kind"), str) and row["kind"], "event kind required")
        if start <= row["at_ns"] <= end:
            events.append({"id": row["id"], "kind": row["kind"], "at_ns": row["at_ns"]})
    counters = defaultdict(list)
    for row in _rows(data["counters"]):
        require(row.get("clock_id") == clock and _stamp(row.get("at_ns")), "unmapped counter timestamp")
        require(isinstance(row.get("stream"), str) and row["stream"] and number(row.get("value")),
                "invalid cumulative counter")
        counters[row["stream"]].append(row)
    resets = []
    for stream, rows in sorted(counters.items()):
        ordered_rows = sorted(rows, key=lambda x: (x["at_ns"], x["id"]))
        for before, after in zip(ordered_rows, ordered_rows[1:]):
            require(before["at_ns"] != after["at_ns"] or before["value"] == after["value"],
                    "conflicting counter values at one timestamp")
            if after["value"] < before["value"]:
                resets.append({"stream": stream, "at_ns": after["at_ns"]})
                missing.add("counter reset: explicit generation/baseline required; no transfer delta inferred")
    unclassified = by_set.get((), 0)
    return {
        "version": 1, "clock_id": clock, "window": window,
        "window_wall_seconds": (end - start) / 1e9,
        "observed_union_wall_seconds": (end - start - unclassified) / 1e9,
        "unclassified_wall_seconds": unclassified / 1e9,
        "category_union_wall_seconds": {k: by_category[k] / 1e9 if k in observed else None for k in CATEGORIES},
        "exclusive_category_sets": [{"categories": list(k), "wall_seconds": v / 1e9}
                                    for k, v in sorted(by_set.items())],
        "timeline": timeline, "unknown_interval_ids": sorted(unknown),
        "duration_costs": totals, "cost_scope": "supplied receipts only; unplaced, not window wall time",
        "events": sorted(events, key=lambda x: (x["at_ns"], x["id"])),
        "counter_resets": resets, "missing_instrumentation": sorted(missing),
        "interpretation": "category unions overlap; only exclusive sets add to window wall; gaps are not administrative evidence",
        "decision": "timing_evidence_only_not_causal_or_capacity_qualification",
        "eta": None,
    }


def main() -> None:
    """Read one explicitly supplied bundle; never follow embedded paths."""
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipts", type=Path)
    args = parser.parse_args()
    try:
        result = summarize(json.loads(args.receipts.read_text()))
    except (OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError):
        parser.exit(2, "Source-wait report failed: invalid or unreadable receipt bundle.\n")
    print(json.dumps(result, sort_keys=True, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
