"""Executive output charts and operator inventory over registered workload providers."""

from dataclasses import dataclass
import json
from pathlib import Path

from enrichment_overview import (
    EMPTY,
    HOUSE,
    PHOTO,
    REPORT,
    VIDEO,
    fresh,
    geo_metric,
    geometry_exhausted,
    geometry_report_gate,
    maximum,
    native_video_query,
    paced,
    result_targets,
    select,
)


@dataclass(frozen=True)
class Operator:
    title: str
    service: str
    executor: str
    unit: str
    evidence: str = "Saved outputs"
    floor: str = "Unknown"


# Service names are production roles. Exporter instances are never worker nodes.
OPERATORS = {
    'rough-cricket': Operator('Cricket rough enrichment','household-video-rough / rough Mac Daft workers','Mac MPS + ChatGPT Luna; Piglet state','videos','Candidate video sets; no canonical action credit',floor='Protected baseline workers unchanged; rough increment measured separately'),
    'general-thin': Operator('General video thin slice','Finite Daft stage adapter; Piglet evaluation index','Mac CPU / saved results; Piglet publication','videos','Closed four-example evaluation; no new model requests or production dispatch',floor='Existing workers unchanged'),
    "geometry": Operator(
        "Photo body joints",
        "com.panderosystems.photo-geometry-producer / photo-geometry-fleet",
        "Mac CPU + accepted remote profiles",
        "photos",
    ),
    "video": Operator(
        "Household video joints and tracks",
        "household-video-source / household-video-chunks / household-video-index",
        "Piglet GPU + remote CPU + optional Mac",
        "videos",
        "New evidence · original acceptance window",
    ),
    "actions": Operator(
        "Group action linking",
        "com.panderosystems.private-photo-library-groups",
        "Mac Metal + piglet RTX",
        "photos",
        floor="3 Mac + 3 RTX at full duty",
    ),
    "participants": Operator(
        "Participant linking",
        "com.panderosystems.private-photo-library-participants",
        "Mac",
        "linked mentions",
        floor="1 participant lane",
    ),
    "faces": Operator(
        "Life stage and action per face",
        "com.panderosystems.private-photo-library-worker",
        "Mac Metal + piglet RTX",
        "faces",
    ),
    "reuse": Operator(
        "Saved-action reuse",
        "Group action queue · saved-evidence path",
        "Saved evidence",
        "photos",
        "Reused outputs",
    ),
    "planner": Operator(
        "Residual action planning",
        "Action plan snapshot",
        "Unknown",
        "photos",
        "Plan cutoff only",
    ),
    "ocr": Operator(
        "Library OCR tags",
        "Library inventory · native OCR reuse",
        "All workers",
        "photos",
        "Reused OCR tags",
    ),
    "age": Operator(
        "Age evidence refresh",
        "com.panderosystems.private-photo-library-age-evidence",
        "Mac",
        "faces",
        "Last refresh scan only",
    ),
    "caption": Operator(
        "Basic-caption recovery",
        "caption-recovery/process.py + verify-cr2.py",
        "Mac Metal + piglet RTX",
        "captions",
    ),
    "audio": Operator(
        "Video audio analysis",
        "audio-story/worker.py + knowledge-index-whisper",
        "Audio worker pool",
        "videos",
        "Durable speech/no-audio decisions",
    ),
    "pet": Operator(
        "Waffles identification",
        "com.panderosystems.waffles-worker",
        "Waffles workers",
        "photos",
    ),
    "downstream": Operator(
        "Local action projection",
        "com.panderosystems.private-photo-action-consumer",
        "Mac",
        "batches",
        "Local projection commits",
    ),
    "semantic": Operator(
        "Semantic action publication",
        "Unknown",
        "Unknown",
        "outputs",
        "Canonical useful throughput unmeasured",
    ),
    "cricket": Operator(
        "Cricket album indexing",
        "cricket/worker.py",
        "Configured album backends",
        "album jobs",
        "Separate from household videos",
    ),
    "library-captions": Operator(
        "Combined library captions",
        "Local Bonsai + Luna captions",
        "All caption producers",
        "media versions",
        "First retained caption. 2026-11-30 19:47 UTC eligibility review: 0 of 667 dispatchable. "
        "112 covered by copy rule, 549 trashed, 1 health-excluded, 5 video source errors with no exact Immich row.",
    ),
    "summary": Operator(
        "Media summary writing",
        "Knowledge index · media pipeline",
        "RTX primary / Mac Metal / cache",
        "Parquet writes",
        "Saved writes; sources may repeat",
    ),
    "frigate": Operator(
        "Frigate detection",
        "frigate/Deployment/frigate",
        "Frigate detector",
        "outputs",
        "Service FPS only; durable output unknown",
    ),
    "immich": Operator(
        "Immich face queues",
        "Immich face detection / facial recognition",
        "Immich worker pool",
        "outputs",
        "Queue operations; durable output unknown",
    ),
}

# Ownership is the durable operating role responsible for these results. The service
# and executor are enumerated separately; an observing exporter does not own inference.
OWNERS = {
    'rough-cricket': 'Rough video enrichment coordinator',
    'general-thin': 'Rough video implementation owner',
    "geometry": "Photo geometry fleet",
    "video": "Household video extraction",
    "actions": "Photo group-action enrichment",
    "participants": "Photo participant enrichment",
    "faces": "Photo library enrichment",
    "reuse": "Photo group-action enrichment",
    "planner": "Photo group-action enrichment",
    "ocr": "Photo library enrichment",
    "age": "Photo library enrichment",
    "caption": "Knowledge index caption recovery",
    "audio": "Knowledge index audio processing",
    "pet": "Immich pet tagging",
    "downstream": "Downstream action backfill",
    "semantic": "Downstream action backfill",
    "cricket": "Cricket album indexer",
    "library-captions": "Knowledge index",
    "summary": "Knowledge index media pipeline",
    "frigate": "Frigate NVR",
    "immich": "Immich media processing",
}

# These keys are read from the independently maintained resource and observer registries.
REGISTRY_KEYS = {
    "cricket-indexer": "cricket",
    "knowledge-index": "library-captions",
    "knowledge-index/media-summary": "summary",
    "library-face-observations": "faces",
    "immich-pet-tagger": "pet",
    "knowledge-index/caption-recovery": "caption",
    "frigate": "frigate",
    "immich": "immich",
}
REGISTRY = Path(__file__).resolve().parents[1] / "perf"


def registered_ids(registry=REGISTRY):
    resources = json.loads((registry / "shared-workloads.json").read_bytes())
    observers = json.loads((registry / "shared-workload-observers.json").read_bytes())
    return set(observers["workloads"]).union(
        *(row["workloads"] for row in resources.values())
    )


def _all(workloads, registry=REGISTRY):
    works = {w.key: w for w in workloads}
    missing = (set(works) | set(REGISTRY_KEYS.values())) - OPERATORS.keys()
    missing_registry = registered_ids(registry) - REGISTRY_KEYS.keys()
    missing.update(OPERATORS.keys() - OWNERS.keys())
    if missing or missing_registry:
        raise ValueError(
            "Unmapped executive workloads: "
            + ", ".join(sorted(missing | missing_registry))
        )
    return works


def _current(expr, stamp, ttl=180):
    return f"({expr}) and on() ({fresh(stamp, ttl)})"


def _provider(workloads, key):
    """Return a qualified observation clock, remainder, worker count and its unit."""
    w = workloads.get(key)
    stamp = w.stamp if w else ""
    left = w.remaining if w else ""
    worker = ""
    worker_unit = "Unknown"
    ttl = 180
    if key == 'general-thin':
        worker='sum(household_general_thin_active_tasks{job="proxmox-node-exporter",instance="pumped-piglet",scope="general-stages-four-videos"})'
        worker_unit='Active tasks in closed finite test';ttl=90
    if key == 'rough-cricket':
        labels='job="proxmox-node-exporter",instance="pumped-piglet",profile=~"$rough_profile"'
        heartbeat='household_rough_worker_timestamp_seconds{'+labels+'}'
        worker='sum(household_rough_active{'+labels+'} and on(worker,kind,profile,job,instance) ('+fresh(heartbeat,90)+'))'
        worker_unit='Fresh owned tasks (not processes)';ttl=90
    if key == "video":
        # Canonical claims are deliberately not called running model workers.
        worker = "sum(" + native_video_query("active_chunk_claims", by="backend") + ")"
        ttl = 90
        worker_unit = "Owned chunk claims (not processes)"
    elif key == "geometry":
        worker = f"({geo_metric('baseline_active_workers')} + {geo_metric('increment_active_workers')}) and on(job,instance) ({geo_metric('worker_status_unknown')} == 0) and on(job,instance) ({geometry_report_gate()}) and on(job,instance) ({fresh(geo_metric('worker_heartbeat_timestamp_seconds'),120)})"
        ttl = 120
        worker_unit = "Observed local workers"
    elif key == "actions":
        lab = 'stage="library-group-actions"'
        worker = _current(
            f"sum(max by(backend) ({select(PHOTO+'backend_running',lab)}))",
            maximum(PHOTO + "backend_observed_timestamp_seconds", lab),
        )
        worker_unit = "Claimed backend jobs"
    elif key == "reuse":
        stamp = maximum(REPORT)
    elif key == "downstream":
        stamp = maximum(
            "knowledge_index_action_backfill_exporter_observed_timestamp_seconds"
        )
    elif key == "semantic":
        # This collector explicitly reports measurement availability. A snapshot does not prove a write.
        stamp = maximum(
            "knowledge_index_action_backfill_exporter_observed_timestamp_seconds"
        )
    elif key == "cricket":
        stamp = maximum("cricket_heartbeat_timestamp_seconds")
        left = 'sum(max by(state) (cricket_jobs{state=~"queued|running"}))'
        worker = 'sum(max by(backend) (cricket_workers{kind="active"}))'
        worker_unit = "Active album workers"
    elif key == "library-captions":
        stamp = maximum("knowledge_index_last_run_timestamp_seconds")
        # An exact gap does not establish native availability, health or copy
        # eligibility. Only an empty fresh gap set proves zero dispatchable gaps.
        left = f"({_caption_gaps()} == 0)"
        ttl = 900
    elif key == "summary":
        stamp = maximum("media_pipeline_heartbeat_timestamp_seconds")
        left = "sum(max by(enricher) (media_pipeline_queue))"
        worker = "sum(max by(enricher,backend) (media_pipeline_backend_in_flight))"
        worker_unit = "In-flight model requests"
    elif key == "frigate":
        stamp = maximum("photo_frigate_last_poll_timestamp_seconds")
    elif key == "immich":
        stamp = maximum(
            "immich_observer_last_success_timestamp_seconds", 'source="queues"'
        )
        left = 'sum(max by(queue,state) (immich_queue_jobs{queue=~"face_detection|facial_recognition",state=~"waiting|prioritized|delayed|active"})) and on() (max(immich_observer_source_up{source="queues"}) == 1)'
    elif key == "pet":
        worker = "sum(max by(worker) (waffles_worker_active_instances))"
        worker_unit = "Active worker instances"
    return (
        stamp,
        _current(left, stamp, ttl) if left and stamp else "",
        _current(worker, stamp, ttl) if worker and stamp else "",
        worker_unit,
    )


def executive_targets(workloads, *, cumulative):
    """One explicitly scoped output measure per workload/backend where qualified."""
    works = _all(workloads)
    pairs = []
    for key, op in OPERATORS.items():
        w = works.get(key)
        unit = op.unit if cumulative else op.unit + "/min"
        stamp, _, _, _ = _provider(works, key)
        expression = ""
        executor = op.executor
        if key in {
            "geometry",
            "actions",
            "video",
            "faces",
            "pet",
            "caption",
            "downstream",
            "reuse",
            "rough-cricket",
            "general-thin",
        }:
            for expr, label in result_targets(w, cumulative=cumulative):
                gate = stamp
                if key == "geometry":
                    val = expr  # The geometry provider enforces its own access/report/worker cutoff.
                else:
                    val = _current(expr, gate, 90 if key == "video" else 180)
                pairs.append((val, f"{op.title} · {label} · {unit}"))
            continue
        if key == "participants":
            raw = 'knowledge_index_participant_mentions{state="linked"}'
            expression = (
                _current(f"max({raw})", stamp) if cumulative else paced(raw, stamp)
            )
        elif key == "ocr":
            raw = select(PHOTO + "items", 'stage="library-ocr-tags",state="reused"')
            expression = (
                _current(f"max({raw})", stamp) if cumulative else paced(raw, stamp)
            )
        elif key == "audio":
            # The backend attempts counter includes retries/cache. Use the distinct durable queue outcomes.
            raw = 'knowledge_index_audio_jobs{stage="audio",state=~"speech|no_audio|no_speech"}'
            total = f"sum(max by(state) ({raw}))"
            if cumulative:
                expression = _current(total, stamp)
            else:
                scope = f"({total})[15m:1m]"
                expression = _current(
                    f"clamp_min(deriv({scope}),0)*60 and (changes({scope}) >= 2) and (resets({scope}) == 0)",
                    stamp,
                )
        elif key == "cricket":
            raw = 'cricket_jobs{state="complete"}'
            expression = (
                _current(f"max({raw})", stamp) if cumulative else paced(raw, stamp)
            )
        elif key == "library-captions":
            ok = "and on(instance,job) (knowledge_index_exporter_success == 1)"
            if cumulative:
                expression = _current(
                    f'sum(max by(coverage) (knowledge_index_caption_coverage{{coverage=~"local_only|luna_only|both"}} {ok}))',
                    stamp,
                    900,
                )
            else:
                expression = _current(
                    f"max(knowledge_index_caption_first_saved_last_ten_minutes {ok}) / 10",
                    stamp,
                    900,
                )
        elif key == "summary":
            raw = "media_pipeline_backend_saved_total"
            expr = raw if cumulative else f"rate({raw}[15m])*60"
            expression = f"max by(enricher,backend) (({expr}) and on(instance,job,enricher) ({fresh('media_pipeline_heartbeat_timestamp_seconds')}))"
            executor = "{{enricher}} / {{backend}}"
        pairs.append((expression or EMPTY, f"{op.title} · {executor} · {unit}"))
    return pairs


def _label(expr, labels):
    for key, value in labels.items():
        expr = f'label_replace(({expr}),"{key}",{json.dumps(value,ensure_ascii=False)},"","")'
    return expr


# State codes are projected from one native observation type at a time.
# A visible historical queue, recent save, or known owner cannot establish activity.
STATE = {
    0: "Observed idle workers",
    1: "Active workers",
    2: "No claimed jobs",
    3: "Processing claimed jobs",
    4: "No requests in flight",
    5: "Requests in flight",
    6: "Queue drained",
    7: "Work remaining",
    8: "Stale observation",
    9: "Waiting for input",
    10: "Snapshot observed",
    11: "Service up",
    12: "Service down",
    13: "Output measurement unavailable",
    14: "Fleet scope covered",
    15: "Dispatch eligibility unknown",
    16: "No exact caption gaps",
    17: "No outstanding chunk claims",
    18: "Outstanding claims · not process occupancy",
}


def _caption_gaps():
    """Keep the successful catalog read and its clock on the same exporter."""
    return (
        'max(knowledge_index_caption_coverage{coverage="neither"} '
        'and on(instance,job,hostname) (knowledge_index_exporter_success == 1) '
        'and on(instance,job,hostname) (' + fresh("knowledge_index_last_run_timestamp_seconds", 900) + '))'
    )


def _state(key, stamp, remaining, worker):
    if not stamp:
        return ""
    ttl = {"geometry": 120, "video": 90, "library-captions": 900}.get(key, 180)
    current = []
    if key == "geometry":
        # Queue disposition remains provable when the exhausted worker stops heartbeating.
        current.append(f"max({geometry_exhausted()})*0+14")
    if worker:
        base = {"actions": 2, "summary": 4, "video": 17, "rough-cricket":17}.get(key, 0)
        current.append(f"sgn(max(({worker}) >= 0)) + {base}")
    elif key == "semantic":
        measured = "max(knowledge_index_action_backfill_verified_throughput_measured)"
        current.append(_current(f"(({measured} == 0)*0 + 13)", stamp))
    elif key == "library-captions":
        current.append(f"16 - sgn({_caption_gaps()} >= 0)")
    elif key == "frigate":
        current.append(_current("12 - max(photo_frigate_service_up)", stamp))
    elif key in {"planner", "age", "reuse", "downstream"}:
        # The clock measures a last snapshot/commit; its existence never implies a live worker.
        actual = {
            "reuse": maximum("knowledge_index_saved_action_updated_timestamp_seconds"),
            "downstream": maximum(
                "knowledge_index_action_backfill_incremental_updated_timestamp_seconds"
            ),
        }.get(key, stamp)
        current.append(_current(f"(({actual}) > 0)*0 + 10", stamp))
    elif remaining:
        current.append(f"sgn(max(({remaining}) >= 0)) + 6")
    stale = f"((time() - ({stamp})) >= {ttl}) * 0 + 8"
    return " or on() ".join(f"({q})" for q in [*current, stale])


def _table_rates(workloads):
    """Select one scope per row; remote geometry profile totals can overlap the base."""
    by_title = {}
    for expression, legend in executive_targets(workloads, cumulative=False):
        if expression != EMPTY:
            by_title.setdefault(legend.split(" · ", 1)[0], []).append(expression)
    result = {}
    for key, op in OPERATORS.items():
        exprs = by_title.get(op.title, [])
        if exprs:
            # Other workloads partition by native backend within the same output unit.
            # Geometry's first expression is the measured base-profile unique-source rate.
            result[key] = f"sum({exprs[0]})"
    return result


def _numeric_label(field, query):
    """Make a one-row dimensional value. Missing or non-finite readings stay unknown."""
    fallback = _label(
        "vector(1)", {field: "Unobserved" if field == "state" else "Unknown"}
    )
    if not query:
        return fallback
    value = f"max({query})"
    # Positive infinity and NaN must not be exposed as a measured count or rate.
    finite = f"(({value}) < +Inf) >= 0"
    return f'(count_values("{field}", {finite}) or on() ({fallback}))'


def operator_table(panel, workloads, *, y):
    """Produce one native row per operator; labels carry the actual observed columns."""
    works = _all(workloads)
    rates = _table_rates(workloads)
    rows = []
    for key, op in OPERATORS.items():
        stamp, left, worker, worker_unit = _provider(works, key)
        remaining_unit = (
            works[key].unit
            if key in works
            else {
                "cricket": "album jobs",
                "immich": "queue operations",
                "library-captions": "dispatchable media versions",
                "summary": "items",
            }.get(key, "Unknown")
        )
        static = {
            "workload": op.title,
            "owner": OWNERS[key],
            "executor": op.executor,
            "service": op.service,
            "floor": op.floor,
            "worker_unit": worker_unit,
            "evidence": op.evidence,
            "remaining_unit": remaining_unit,
            "rate_unit": op.unit
            + "/min"
            + (" · base profile" if key == "geometry" else ""),
        }
        if key == "video":
            static["pipeline_url"] = "/d/household-video-flow"
        measures = {
            "remaining": left,
            "occupancy": worker,
            "age": f"time() - ({stamp})" if stamp else "",
            "state": _state(key, stamp, left, worker),
            "rate": rates.get(key),
        }
        # Each side is exactly one sample with value one. group_left copies the
        # numeric label, not a source's identity; missing fields preserve the row.
        row = _label("vector(1)", static)
        if key == "library-captions":
            # Keep the live raw count visible beside the eligible-work column.
            # The historical eligibility check only describes its dated cohort.
            gap = _numeric_label("raw_gaps", _caption_gaps())
            row = (f'label_replace(({row} * on() group_left(raw_gaps) {gap}), '
                   '"remaining_unit", "dispatchable versions · raw gaps: $1", "raw_gaps", "(.+)")')
        for field, value in measures.items():
            row = f"({row} * on() group_left({field}) {_numeric_label(field, value)})"
        rows.append(row)
    targets = [(" or ".join(rows), "Workload inventory")]
    p = panel(
        "table",
        "Workloads, operators and current observations",
        targets,
        0,
        y,
        24,
        14,
        description="Each workload retains an inventory row when its measurements are unavailable. Owner identifies the accountable operation. The state distinguishes observed workers, claims, requests and queue dispositions. Output rates retain their native units. Geometry shows selected-base rate here and separate accepted remote profiles in the chart. The configured floor is a reservation. Reporter age can differ from the last saved result.",
        extra={
            "options": {
                "showHeader": True,
                "cellHeight": "sm",
                "footer": {"show": False},
            }
        },
    )
    p["id"] = 9130
    for target in p["targets"]:
        target.update(instant=True, range=False, format="time_series")
    names = {
        "workload": "Workload",
        "owner": "Accountable owner",
        "state": "State",
        "executor": "Node / backend",
        "pipeline_url": "Live pipeline",
        "rate": "Useful rate",
        "rate_unit": "Rate unit",
        "remaining": "Remaining",
        "remaining_unit": "Remainder unit",
        "occupancy": "Observed occupancy",
        "worker_unit": "Occupancy unit",
        "floor": "Protected floor",
        "age": "Report age (s)",
        "service": "Service / worker",
        "evidence": "Output scope",
    }
    p["transformations"] = [
        {"id": "labelsToFields", "options": {"mode": "columns"}},
        {"id": "merge", "options": {}},
        {
            "id": "convertFieldType",
            "options": {
                "conversions": [
                    {"targetField": field, "destinationType": "number"}
                    for field in ("state", "rate", "remaining", "occupancy", "age")
                ]
            },
        },
        {"id": "filterFieldsByName", "options": {"include": {"names": list(names)}}},
        {
            "id": "organize",
            "options": {
                "indexByName": {key: i for i, key in enumerate(names)},
                "renameByName": names,
            },
        },
    ]
    p["fieldConfig"]["defaults"]["noValue"] = "Unknown"
    for field, width in (
        ("Workload", 244),
        ("Accountable owner", 244),
        ("State", 177),
        ("Node / backend", 212),
    ):
        p["fieldConfig"]["overrides"].append(
            {
                "matcher": {"id": "byName", "options": field},
                "properties": [{"id": "custom.width", "value": width}],
            }
        )
    p["fieldConfig"]["overrides"].append({"matcher": {"id": "byName", "options": "Live pipeline"},
        "properties": [{"id": "custom.width", "value": 105}, {"id": "noValue", "value": ""},
            {"id": "links", "value": [{"title": "Open live pipeline", "url": "${__value.raw}", "oneClick": True}]},
            {"id": "mappings", "value": [{"type": "value", "options": {"/d/household-video-flow": {"text": "Open flow"}}}]}]})
    for field, decimals in (("Useful rate", 2), ("Report age (s)", 0)):
        p["fieldConfig"]["overrides"].append(
            {
                "matcher": {"id": "byName", "options": field},
                "properties": [{"id": "decimals", "value": decimals}],
            }
        )
    p["fieldConfig"]["overrides"].append(
        {
            "matcher": {"id": "byName", "options": "State"},
            "properties": [
                {"id": "noValue", "value": "Unobserved"},
                {
                    "id": "mappings",
                    "value": [
                        {
                            "type": "value",
                            "options": {str(k): {"text": v} for k, v in STATE.items()},
                        }
                    ],
                },
            ],
        }
    )
    return p
