#!/usr/bin/env python3
"""Build a Grafana comparison from closed, aggregate-only photo-window reviews."""

import argparse
import json
import math
from copy import deepcopy
from dataclasses import dataclass
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path

BACKENDS = {"mac-metal": "Mac Metal", "rtx3070": "RTX 3070"}
DS = {"type": "prometheus", "uid": "prometheus"}
TERMINAL = ("complete", "withheld", "reused", "error")


def utc(ns):
    return datetime.fromtimestamp(ns / 1e9, UTC).strftime("%Y-%m-%d %H:%M:%S UTC")


def count(value):
    if type(value) is not int or value < 0:
        raise ValueError("Expected a nonnegative integer count")
    return value


@dataclass(frozen=True)
class Window:
    label: str
    data: dict
    seconds: float
    terminal_photos: int
    projected_seconds: float | None
    receipt_hash: str


def window(label: str, path: Path | str) -> Window:
    """Check per-GPU counts and recompute the disposition projection."""
    raw = Path(path).read_bytes()
    data = json.loads(raw)
    elapsed = (data["end_ns"] - data["start_ns"]) / 1e9
    if elapsed <= 0 or not math.isclose(elapsed, data["duration_s"], abs_tol=0.001):
        raise ValueError("Closed window timestamps and elapsed seconds must agree")
    saved = data["new_complete_checkpoints"]
    verified = data["reader_verified_new_useful_photos"]
    if saved.keys() != BACKENDS.keys() or verified.keys() != BACKENDS.keys():
        raise ValueError("Expected Mac Metal and RTX 3070 backend counts")
    if any(count(verified[b]) > count(saved[b]) for b in BACKENDS):
        raise ValueError("Reader-verified outputs exceed saved checkpoints")
    if sum(saved.values()) != data["states"].get("complete", 0):
        raise ValueError("Complete checkpoint breakdown does not match the total")
    terminal = sum(count(data["states"].get(s, 0)) for s in TERMINAL)
    eta_seconds = (
        count(data["fixed_remaining_photos"]) * elapsed / terminal if terminal else None
    )
    hours = data["projected_queue_disposition_hours"]
    if (hours is None) != (eta_seconds is None) or (
        hours is not None and not math.isclose(eta_seconds / 3600, hours, rel_tol=1e-9)
    ):
        raise ValueError("Queue projection differs from the measured terminal rate")
    return Window(label, data, elapsed, terminal, eta_seconds, sha256(raw).hexdigest())


def lane_summary(data):
    """Count observed queue-claim pairs; retain all levels during wind-down."""
    pairs = []
    for key, samples in sorted(data.get("lane_mix_samples", {}).items()):
        lanes = json.loads(key)
        pairs.append(
            f"{lanes.get('mac-metal', 0)} / {lanes.get('rtx3070', 0)} × {samples}"
        )
    return ", ".join(pairs) or "Unobserved"


def multi_face_remainder(work_mix, reviewed):
    sizes = {int(size): count(n) for size, n in work_mix["native_face_counts"].items()}
    if (
        min(sizes) < 1
        or work_mix["unknown_or_changed"] != 0
        or work_mix["scope_sha256"] != reviewed.data["scope_sha256"]
        or sum(sizes.values()) != reviewed.data["fixed_remaining_photos"]
        or sum(sizes.values()) != work_mix["same_version_photos"]
    ):
        raise ValueError(
            "Face-count evidence must account for the entire fixed cohort at the same source versions"
        )
    return sum(n for size, n in sizes.items() if size > 1), sizes.get(1, 0)


def finish(seconds, observed_ns):
    if seconds is None:
        return "Unmeasured"
    return f"{seconds / 3600:.1f} h · {utc(observed_ns + round(seconds * 1e9))}"


def photo_layout(panels, comparisons, multi, remaining):
    """Use the provisioned Knowledge Index photo row, preserving its positions and styles."""
    path = (
        Path(__file__).resolve().parents[2]
        / "gitops/clusters/homelab/apps/photo-enrichment/knowledge-index-dashboard.yaml"
    )
    source = json.loads(path.read_text().split("  knowledge-index.json: |", 1)[1])
    original = {p["id"]: p for p in source["panels"]}
    by_id = {p["id"]: p for p in panels}
    result = []

    def copy_panel(source_id, panel_id, y, **updates):
        panel = deepcopy(original[source_id])
        panel.update(id=panel_id, **updates)
        panel["gridPos"]["y"] = y
        for target in panel.get("targets", []):
            target["expr"] = target["expr"].replace(
                'instance=~"$instance",stage=~"$photo_stage"',
                'stage="library-group-actions"',
            )
        result.append(panel)
        return panel

    copy_panel(
        247, 20, 0, title="Photo processing · group-action linking and live tuning"
    )
    for source_id in range(248, 254):
        panel = copy_panel(source_id, source_id, 1)
        panel.pop("transformations", None)
        if source_id == 248:
            panel["description"] = "Group-action photos with a saved or reused result."
        if source_id == 251:
            target = panel["targets"][0]
            target["expr"] = target["expr"].replace(
                "failed|withheld", "error|failed|withheld"
            )

    observed = 'knowledge_index_photo_stage_backend_observed_timestamp_seconds{stage="library-group-actions"}'
    fresh = f"(({observed} > time() - 180) and ({observed} <= time() + 5))"
    for source_id, panel_id in ((273, 11), (274, 21)):
        panel = copy_panel(source_id, panel_id, 5)
        target = panel["targets"][0]
        target.update(legendFormat="{{backend}}", instant=False, range=True)
        target["expr"] = f"({target['expr']}) and on(stage) max by(stage) ({fresh})"
        panel["fieldConfig"]["overrides"] = by_id[10]["fieldConfig"]["overrides"]
        panel["description"] = (
            "Saved group-action photos by GPU. The before/after bars below count photos independently checked in the reader."
        )

    def bars(source_id, panel_id, title, y, values, unit, description):
        targets = [
            {
                "expr": f"vector({value})",
                "legendFormat": label,
                "refId": chr(65 + i),
                "instant": True,
                "range": False,
            }
            for i, (label, value) in enumerate(values)
            if value is not None
        ]
        panel = copy_panel(
            source_id,
            panel_id,
            y,
            title=title,
            targets=targets,
            description=description,
        )
        panel["fieldConfig"]["defaults"]["unit"] = unit
        panel["fieldConfig"]["defaults"].pop("max", None)
        return panel

    rate_unit = "suffix: photos/min"
    verified = "Distinct photos with a saved action and actor binding verified in the served reader. Both rates use the recorded window duration."
    for idx, (backend, name) in enumerate(BACKENDS.items()):
        bars(
            275 + idx,
            22 + idx,
            f"Group-action linking · {name} before and after",
            12,
            [(label, values[backend]) for label, values in comparisons],
            rate_unit,
            verified,
        )
    bars(
        275,
        2,
        "Reader-verified photos per minute · both GPUs",
        19,
        [(label, values["combined"]) for label, values in comparisons],
        rate_unit,
        verified,
    )
    running = by_id[10]
    running["gridPos"] = {**original[276]["gridPos"], "y": 19}
    result.append(running)
    for source_id, panel_id, metric, title, info in (
        (
            275,
            3,
            "terminal",
            "Time to drain the frozen queue",
            "Completed, reused, withheld and terminal errors count toward drain.",
        ),
        (
            276,
            12,
            "positive",
            "Time if every remaining photo yields an action",
            "Sensitivity estimate using reader-verified positive photos. The actual number of remaining positives is unknown.",
        ),
    ):
        values = []
        for label, data in comparisons:
            if multi is not None:
                values.append((f"{label} · groups", data[metric + "_groups"]))
            values.append((f"{label} · all photos", data[metric + "_all"]))
        bars(
            source_id,
            panel_id,
            title,
            26,
            values,
            "s",
            info
            + f" Frozen cohort of {remaining:,} photos. Unmeasured durations have no bar.",
        )
    for source_id in (254, 255):
        panel = copy_panel(source_id, source_id, 33)
        panel.pop("transformations", None)

    for idx, (backend, name) in enumerate(BACKENDS.items()):
        bars(
            275 + idx,
            24 + idx,
            f"{name} terminal job latency (p95)",
            40,
            [(label, values["p95"][backend]) for label, values in comparisons],
            "s",
            "End-to-end terminal job latency in the closed measurement window.",
        )
    audit = copy_panel(
        247, 30, 47, title="Measurement details and stopped trials", collapsed=True
    )
    y = 48
    for panel in panels:
        if panel["id"] == 10:
            continue
        panel["id"] = {2: 32, 3: 33, 12: 34}.get(panel["id"], panel["id"])
        panel["gridPos"]["y"] = y
        y += panel["gridPos"]["h"]
        audit["panels"].append(panel)
    return result


def dashboard(
    windows,
    observed_ns,
    decision,
    stopped=(),
    components=None,
    work_mix=None,
    comparison_labels=None,
):
    if not windows or len({w.label for w in windows}) != len(windows):
        raise ValueError("Window names must be present and distinct")
    if (
        len(
            {
                (w.data["fixed_remaining_photos"], w.data["scope_sha256"])
                for w in windows
            }
        )
        != 1
    ):
        raise ValueError("Every window must use the same frozen remainder")
    multi, single = (
        multi_face_remainder(work_mix, windows[0])
        if work_mix is not None
        else (None, None)
    )
    panels = []
    y = 0

    def add(kind, title, height, **config):
        nonlocal y
        panels.append(
            dict(
                id=len(panels) + 1,
                type=kind,
                title=title,
                gridPos={"x": 0, "y": y, "w": 24, "h": height},
                **config,
            )
        )
        y += height

    def note(title, lines, height):
        add(
            "text",
            title,
            height,
            options={"mode": "markdown", "content": "\n".join(lines)},
        )

    def table(title, headings, rows, footer):
        lines = ["| " + " | ".join(headings) + " |", "|" + "---|" * len(headings)]
        lines.extend("| " + " | ".join(map(str, row)) + " |" for row in rows)
        note(title, lines + ["", footer], 6 + (len(rows) + 1) // 2)

    note("Group-action decision", [decision], 5 + 2 * decision.count("\n\n"))
    targets, progress, quality, observations, costs = [], [], [], [], []
    comparison_labels = comparison_labels or [w.label for w in windows]
    if len(set(comparison_labels)) != len(comparison_labels) or set(
        comparison_labels
    ) - {w.label for w in windows}:
        raise ValueError("Comparison labels must identify distinct closed windows")
    compared = {}
    useful_sensitivity = []
    for reviewed in windows:
        label, data, seconds = reviewed.label, reviewed.data, reviewed.seconds
        terminal, eta = reviewed.terminal_photos, reviewed.projected_seconds
        verified = data["reader_verified_new_useful_photos"]
        for backend, total in [
            *((BACKENDS[b], verified[b]) for b in BACKENDS),
            ("Combined", sum(verified.values())),
        ]:
            targets.append(
                {
                    "refId": f"Q{len(targets) + 1}",
                    "expr": f"vector({total} * 60 / {seconds})",
                    "legendFormat": f"{label} · {backend}",
                    "instant": True,
                    "range": False,
                }
            )
        saved = data["new_complete_checkpoints"]
        group_finish = None
        if multi is not None:
            strata = data.get("by_native_face_count") or {}
            group_done = sum(
                count(n)
                for k, bucket in strata.items()
                if k in {"2-4", "5-8", "9-16", "17+"}
                for state, n in bucket["states"].items()
                if state in TERMINAL
            )
            if group_done > terminal:
                raise ValueError(
                    "Multi-face terminal count exceeds the full-window total"
                )
            if group_done:
                group_finish = multi * seconds / group_done
        if multi is not None:
            group_positive = sum(
                count(bucket.get("verified_photos", 0))
                for k, bucket in strata.items()
                if k in {"2-4", "5-8", "9-16", "17+"}
            )
            all_positive = sum(verified.values())
            useful_sensitivity.append(
                (
                    label,
                    f"{all_positive * 60 / seconds:.2f}",
                    finish(
                        multi * seconds / group_positive if group_positive else None,
                        observed_ns,
                    ),
                    finish(
                        data["fixed_remaining_photos"] * seconds / all_positive
                        if all_positive
                        else None,
                        observed_ns,
                    ),
                )
            )
        positives = sum(verified.values())
        compared[label] = {
            **{b: verified[b] * 60 / seconds for b in BACKENDS},
            "combined": positives * 60 / seconds,
            "p95": {b: data["backend_details"][b].get("seconds_p95") for b in BACKENDS},
            "terminal_groups": group_finish,
            "terminal_all": eta,
            "positive_groups": multi * seconds / group_positive
            if multi and group_positive
            else None,
            "positive_all": data["fixed_remaining_photos"] * seconds / positives
            if positives
            else None,
        }
        progress.append(
            (
                label,
                f"{sum(saved.values())} ({saved['mac-metal']} / {saved['rtx3070']})",
                f"{sum(verified.values())} ({verified['mac-metal']} / {verified['rtx3070']})",
                terminal,
                f"{terminal * 60 / seconds:.2f}",
                finish(group_finish, observed_ns),
                finish(eta, observed_ns),
            )
        )
        states = data["states"]
        quality.append(
            (
                label,
                data["verified_actions"],
                data["verified_actors_with_actions"],
                data["verified_actors_abstaining"],
                states.get("withheld", 0),
                states.get("deferred", 0),
                states.get("error", 0),
                sum(data["verification_failures"].values()),
            )
        )
        collection = (
            "Retrospective"
            if data.get("historically_reconstructed")
            else "Forward sampled"
        )
        lanes = lane_summary(data)
        if data.get("components"):
            refs = [c["review_sha256"] for c in data["components"]]
            if not components or any(ref not in components for ref in refs):
                raise ValueError(
                    "Supply each hashed component review for combined windows"
                )
            collection = f"{len(refs)} consecutive windows"
            lanes = " · ".join(
                f"W{index}: {lane_summary(components[ref])}"
                for index, ref in enumerate(refs, 1)
            )
        costs.append(
            (
                label,
                *(
                    f"{details['seconds_p95']:.1f} s"
                    if details.get("seconds_p95") is not None
                    else "No terminal observation"
                    for details in (data["backend_details"][b] for b in BACKENDS)
                ),
                f"{data['terminal_p95_s']:.1f} s"
                if data["terminal_p95_s"] is not None
                else "No terminal observation",
                lanes,
                data.get("participant_delta", {}).get("photos_scanned", "Unobserved"),
            )
        )
        observations.append(
            (
                label,
                utc(data["start_ns"]),
                utc(data["end_ns"]),
                f"{seconds:.2f}",
                collection,
                "`" + reviewed.receipt_hash[:16] + "`",
            )
        )
    add(
        "bargauge",
        "Reader-verified group-action photos per minute · closed windows",
        max(7, 2 * len(windows) + 2),
        datasource=DS,
        targets=targets,
        description="Window labels give group lanes on Mac Metal first and RTX second. Each distinct native photo with at least one action confirmed in the served private reader counts once. Combined includes both backends. Values are fixed to the recorded intervals.",
        fieldConfig={
            "defaults": {
                "unit": "suffix: photos/min",
                "decimals": 2,
                "min": 0,
                "color": {"mode": "palette-classic"},
            },
            "overrides": [],
        },
        options={
            "orientation": "horizontal",
            "displayMode": "basic",
            "reduceOptions": {"calcs": ["lastNotNull"]},
        },
    )
    remaining = windows[0].data["fixed_remaining_photos"]
    table(
        "Queue disposition and projected finish",
        (
            "Window",
            "Complete checkpoints (Mac / RTX)",
            "Reader-verified photos (Mac / RTX)",
            "Terminal photos",
            "Terminal/min",
            "Multi-face groups · duration and finish",
            "Full queue · duration and finish",
        ),
        progress,
        (
            f"**The priority group stage contains {multi:,} photos with two or more native faces.** This estimate uses the measured terminal rate for multi-face photos. The full queue also includes **{single:,} single-face photos**. Its estimate extrapolates the observed rate to that population. "
            if multi is not None
            else ""
        )
        + f"All projections use the same **{remaining:,} pending or running photos** observed at {utc(observed_ns)}. Terminal photos include completed, reused, withheld and permanently failed photos. The estimate assumes a stable mix and no arrivals. The number of remaining photos capable of yielding a supported action is unknown.",
    )
    table(
        "Actor support and processing outcomes",
        (
            "Window",
            "Actions read back",
            "Actors with actions",
            "Actor abstentions",
            "Withheld photos",
            "Deferred jobs",
            "Terminal errors",
            "Readback failures",
        ),
        quality,
        "The reader check covers saved action and native actor bindings. Semantic accuracy and canonical PostgreSQL publication were unmeasured in these windows. A retry can later finish.",
    )
    table(
        "Terminal job latency and protected participant progress",
        (
            "Window",
            "Mac p95",
            "RTX p95",
            "Combined p95",
            "Running Mac / RTX × samples",
            "Participant photos scanned",
        ),
        costs,
        "Small samples make p95 sensitive to a single slow photo. Participant scans are a separate workload and carry no group-action completion credit.",
    )
    table(
        "Window timing and receipt references",
        ("Window", "Start", "End", "Seconds", "Collection", "Review SHA-256 prefix"),
        observations,
        "Retrospective windows reconstruct queue outcomes and check the current served card. A forward window also captures the running lane and peer samples.",
    )
    if stopped:
        stops = []
        for label, reason, path in stopped:
            raw = Path(path).read_bytes()
            if json.loads(raw).get("full_window_closed") is not False:
                raise ValueError(
                    "A warm-up stop must explicitly record an unclosed measurement window"
                )
            stops.append((label, reason, "`" + sha256(raw).hexdigest()[:16] + "`"))
        table(
            "Configurations stopped during warm-up",
            (
                "Group GPU lanes",
                "Observed reason for stop",
                "Stop receipt SHA-256 prefix",
            ),
            stops,
            "These configurations have no closed comparison window. Their five-minute throughput and finish time remain unmeasured.",
        )
    selector = '{stage="library-group-actions",backend=~"mac-metal|rtx3070"}'
    observed = 'knowledge_index_photo_stage_backend_observed_timestamp_seconds{stage="library-group-actions"}'
    fresh = f"(({observed} > time() - 180) and ({observed} <= time() + 5))"
    overrides = [
        {
            "matcher": {"id": "byName", "options": key},
            "properties": [{"id": "displayName", "value": name}],
        }
        for key, name in BACKENDS.items()
    ]
    add(
        "stat",
        "Running group-action jobs by GPU · standing target 3 each",
        4,
        datasource=DS,
        targets=[
            {
                "refId": "A",
                "expr": f"max by(backend) (knowledge_index_photo_stage_backend_running{selector} and on(instance,stage) {fresh})",
                "legendFormat": "{{backend}}",
                "instant": True,
                "range": False,
            }
        ],
        fieldConfig={
            "defaults": {"decimals": 0, "noValue": "Awaiting fresh queue snapshot"},
            "overrides": overrides,
        },
        options={
            "graphMode": "none",
            "textMode": "value_and_name",
            "reduceOptions": {"calcs": ["lastNotNull"]},
        },
        description="The standing allocation is three full-duty group workers on Mac Metal and three on RTX. Each value is a fresh count of group-photo jobs currently claimed on that GPU. A worker can prepare input or wait for its model call. The separately reserved Mac participant worker is excluded. Values expire three minutes after the most recent queue read.",
    )
    panels[-1]["id"] = 10
    if useful_sensitivity:
        table(
            "Useful-only sensitivity · if every remaining photo yielded an action",
            (
                "Window",
                "Verified positives/min",
                f"{multi:,} positive group photos",
                f"{remaining:,} positive photos",
            ),
            useful_sensitivity,
            "These are hypothetical durations and dates for the stated number of positive reader results. Withheld photos and errors do not contribute to this rate. The actual remaining count of positive outputs is unknown. Use the queue-disposition estimates above for backlog drain.",
        )
        panels[-1]["id"] = 12
    panels = photo_layout(
        panels,
        [(label, compared[label]) for label in comparison_labels],
        multi,
        remaining,
    )
    return {
        "uid": "group-action-tuning",
        "title": "Photo group-action tuning",
        "schemaVersion": 39,
        "tags": ["knowledge-index", "photos"],
        "editable": False,
        "refresh": "1m",
        "timezone": "browser",
        "time": {"from": "now-1d", "to": "now"},
        "links": [
            {
                "title": "Knowledge Index live queue",
                "url": "/d/knowledge-index/knowledge-index?var-photo_stage=library-group-actions",
            }
        ],
        "panels": panels,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--window",
        nargs=2,
        metavar=("LABEL", "REVIEW_JSON"),
        action="append",
        required=True,
    )
    parser.add_argument(
        "--scope",
        type=Path,
        required=True,
        help="Private frozen scope.json for these windows (only its count and observation time are published)",
    )
    parser.add_argument(
        "--decision", required=True, help="Reviewed aggregate comparison conclusion"
    )
    parser.add_argument(
        "--stopped",
        nargs=3,
        metavar=("LABEL", "REVIEWED_REASON", "STOP_JSON"),
        action="append",
        default=[],
        help="Report a safety stop separately from measured throughput",
    )
    parser.add_argument(
        "--component",
        type=Path,
        action="append",
        default=[],
        help="Hashed component review of a combined comparison window (repeat per component)",
    )
    parser.add_argument(
        "--work-mix",
        type=Path,
        help="Private source-version-bound fixed-work-mix.json for the multi-face forecast",
    )
    parser.add_argument(
        "--compare-windows",
        nargs=2,
        metavar=("BEFORE", "AFTER"),
        help="Closed window labels for the overview; all windows remain in the details.",
    )
    args = parser.parse_args()
    work_mix = json.loads(args.work_mix.read_bytes()) if args.work_mix else None
    components = {}
    for path in args.component:
        raw = path.read_bytes()
        components[sha256(raw).hexdigest()] = json.loads(raw)
    windows = [window(*w) for w in args.window]
    scope_bytes = args.scope.read_bytes()
    scope_hash = sha256(scope_bytes).hexdigest()
    scope = json.loads(scope_bytes)
    for reviewed in windows:
        if (
            reviewed.data["scope_sha256"] != scope_hash
            or len(scope["jobs"]) != reviewed.data["fixed_remaining_photos"]
        ):
            raise ValueError("Window does not reference the supplied backlog snapshot")
    print(
        json.dumps(
            dashboard(
                windows,
                scope["observed_ns"],
                args.decision,
                args.stopped,
                components,
                work_mix,
                args.compare_windows,
            ),
            indent=2,
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
