"""Publish aggregate saved-action, participant and physical Mac telemetry."""

import argparse
import importlib
import json
import math
import sqlite3
import subprocess
import sys
import time
from contextlib import closing
from pathlib import Path

STAGE = "library-enrichment-executive"
PREFIX = "knowledge_index_"


def mac_samples() -> dict:
    """The existing Waffles observer samples host-wide CPU (all logical cores) for one second."""
    import psutil

    try:
        observer = importlib.import_module("mac_observation")
    except ModuleNotFoundError:
        sys.path.append(str(Path(__file__).resolve().parents[1] / "immich-pet-tagger"))
        observer = importlib.import_module("mac_observation")

    try:
        observed = observer.observe(1.0)
    except (OSError, ValueError, subprocess.SubprocessError):
        # On hosts without an accessible accelerator, CPU and pressure still
        # have independent measurements. Never substitute zero GPU utilization.
        observed = {"cpu_percent": psutil.cpu_percent(interval=1.0)}
        try:
            observed["pressure"] = int(
                subprocess.check_output(
                    ["sysctl", "-n", "kern.memorystatus_vm_pressure_level"],
                    text=True,
                    timeout=3,
                )
            )
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
    return observed


def render(root: Path, host: dict, now: float) -> str:
    lines = []

    def metric(name, description, samples):
        key = PREFIX + name
        lines.extend((f"# HELP {key} {description}", f"# TYPE {key} gauge"))
        for labels, value in samples:
            lines.append(f"{key}{labels} {value}")

    for probe, source, metric_name, help_text in [
        (
            "cpu",
            "cpu_percent",
            "cpu_percent",
            "Whole Mac busy percent normalized across logical CPUs, one second observation.",
        ),
        (
            "gpu",
            "gpu_percent",
            "gpu_percent",
            "Whole Mac physical Apple GPU Device Utilization percent from AGXAccelerator IORegistry.",
        ),
        (
            "memory_pressure",
            "pressure",
            "memory_pressure_level",
            "macOS memory pressure level: 1 normal, 2 warning, 4 critical.",
        ),
    ]:
        value = host.get(source)
        valid = (
            value in (1, 2, 4)
            if probe == "memory_pressure"
            else isinstance(value, (int, float))
            and math.isfinite(value)
            and 0 <= value <= 100
        )
        if valid:
            metric("mac_host_" + metric_name, help_text, [("", value)])
        if probe == "cpu":
            availability = []
        availability.append((f'{{probe="{probe}"}}', int(valid)))
    metric(
        "mac_host_probe_available",
        "Whether this report contains a physical host measurement for this probe.",
        availability,
    )

    with closing(
        sqlite3.connect((root / "group-queue.sqlite3").as_uri() + "?mode=ro", uri=True)
    ) as db:
        count, faces, facts, latest = db.execute(
            """
            SELECT count(*), coalesce(sum(json_extract(outcome,'$.faces')),0),
                coalesce(sum(json_extract(outcome,'$.actions')),0), max(updated)
            FROM jobs WHERE status='reused' AND json_extract(outcome,'$.backend')='saved-evidence'
                AND json_extract(outcome,'$.model_calls')=0 AND json_extract(outcome,'$.unresolved_slots')=0
        """
        ).fetchone()
    label = '{backend="saved-evidence",state="reused"}'
    metric(
        "saved_action_photos",
        "Distinct queue assets with a durable saved-evidence reused outcome, zero model calls and zero unresolved slots.",
        [(label, count)],
    )
    metric(
        "saved_action_faces",
        "Face slots described by the current durable saved-action reuse outcomes.",
        [(label, faces)],
    )
    metric(
        "saved_action_facts",
        "Action entries recorded by the current durable saved-action reuse outcomes.",
        [(label, facts)],
    )
    if latest is not None:
        metric(
            "saved_action_updated_timestamp_seconds",
            "Last saved-action reuse checkpoint update time.",
            [("", latest)],
        )

    plan_path = root / "action-plan-summary.json"
    if plan_path.is_file():
        plan = json.loads(plan_path.read_bytes())
        counts = plan["counts"]
        metric(
            "action_plan_photos",
            "Distinct photos in the saved planner snapshot. These are cutoff counts.",
            [
                (f'{{scope="{scope}"}}', count)
                for scope, count in (
                    ("pending", plan["pending"]),
                    ("scanned", counts["photos_scanned"]),
                    ("residual", counts.get("residual_photos", 0)),
                    ("saved_only_eligible", counts.get("eligible_saved_only", 0)),
                )
            ],
        )
        metric(
            "action_plan_actor_batches",
            "Planned model actor-batches at the same cutoff, including both label orders.",
            [
                ('{scope="without_reuse"}', counts["full_actor_batches_if_no_reuse"]),
                ('{scope="residual"}', counts["residual_actor_batches"]),
            ],
        )
        metric(
            "action_plan_residual_slots",
            "Actor slots unresolved at the planner cutoff.",
            [("", counts["residual_slots"])],
        )
        metric(
            "action_plan_cutoff_timestamp_seconds",
            "Planner evidence cutoff, independent of the report collection time.",
            [("", plan["cutoff"])],
        )

    progress_path = root / "participant-progress.json"
    if progress_path.is_file():
        row = json.loads(progress_path.read_bytes())
        scanned, total = row["photos_scanned"], row["total_photos"]
        metric(
            "participant_photos",
            "Current participant linking scan by unit; failures are a subset of scanned photos.",
            [
                (f'{{state="{state}"}}', count)
                for state, count in (
                    ("total", total),
                    ("scanned", scanned),
                    ("remaining", max(0, total - scanned)),
                    ("failed", row["failed_photos"]),
                )
            ],
        )
        metric(
            "participant_mentions",
            "Linked and unresolved participant references in the current scan window.",
            [
                (f'{{state="{state}"}}', row[key])
                for state, key in (
                    ("linked", "linked_mentions"),
                    ("unresolved", "unresolved_mentions"),
                )
            ],
        )
        metric(
            "participant_updated_timestamp_seconds",
            "Last report from the participant scan itself.",
            [("", row["updated"])],
        )

    metric(
        "enrichment_report_timestamp_seconds",
        "Time this recurring executive reporter collected the local measurements.",
        [("", now)],
    )
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--metrics-host", required=True)
    args = parser.parse_args()
    metrics = render(args.root.resolve(), mac_samples(), time.time())
    importlib.import_module("photo-stage-metrics").publish_textfile(
        metrics, args.metrics_host, STAGE
    )
