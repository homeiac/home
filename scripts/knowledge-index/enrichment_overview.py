"""Grafana executive and per-workload views over private producers' aggregate telemetry."""

from dataclasses import dataclass
from copy import deepcopy

HOME = "/d/knowledge-index/knowledge-index"
GROUP = "/d/group-action-tuning/photo-group-action-tuning"
PHOTO = "knowledge_index_photo_stage_"
VIDEO = "knowledge_index_video_"
MAC = "knowledge_index_mac_host_"
REPORT = "knowledge_index_enrichment_report_timestamp_seconds"
EMPTY = "vector(0) unless vector(0)"
HOSTS = 'job="proxmox-node-exporter",instance=~"pumped-piglet|still-fawn|pve|chief-horse|fun-bedbug"'
RTX = 'DCGM_FI_DEV_GPU_UTIL{job="nvidia-dcgm-exporter",Hostname="k3s-vm-pumped-piglet-gpu"}'
HOUSE = 'scope="household_library",stage="temporal_evidence"'
TRIAL = 'scope="cached_partition_trial",stage="person_joint",backend="mac-cpu"'


def select(name, labels=""):
    return name + ("{" + labels + "}" if labels else "")


def maximum(name, labels=""):
    return "max(" + select(name, labels) + ")"


def states(name, labels, pattern):
    filters = ",".join(x for x in (labels, f'state=~"{pattern}"') if x)
    return f"sum(max by(state) ({select(name, filters)}))"


def fresh(stamp, ttl=180):
    return f"(({stamp}) > time() - {ttl}) and (({stamp}) <= time() + 5)"


def paced(counter, stamp, by="", ttl=180):
    """A gauge slope needs repeated source advances and a current producer report."""
    group = f" by({by})" if by else ""
    window = counter + "[15m]"
    slope = f"clamp_min(deriv({window}), 0) and (changes({window}) >= 2) and (resets({window}) == 0)"
    return f"(max{group}({slope}) * 60) and on() ({fresh(stamp, ttl)})"


@dataclass(frozen=True)
class Work:
    key: str
    title: str
    unit: str
    done: str
    remaining: str
    scope: str
    failed: str
    stamp: str
    rates: str
    totals: str
    legend: str
    link: str
    notes: str
    eta: str = ""
    unavailable: str = "Unavailable"
    freshness_label: str = "Last progress"


def stage(
    key,
    title,
    unit,
    stage_id,
    link,
    backend=False,
    failed="error|failed|withheld|deferred",
):
    scope = f'stage="{stage_id}"'
    items = PHOTO + "items"
    stamp = maximum(PHOTO + "updated_timestamp_seconds", scope)
    remaining = states(items, scope, "pending|running")
    counter = select(
        PHOTO + ("backend_completed" if backend else "items"),
        scope if backend else scope + ',state="complete"',
    )
    total = f"max by(backend) ({counter})" if backend else f"max({counter})"
    rates = paced(counter, stamp, "backend" if backend else "")
    eta = f"(({remaining}) > 0) * 60 / (sum({rates}) > 0)"
    return Work(
        key,
        title,
        unit,
        states(items, scope, "complete|reused"),
        remaining,
        states(items, scope, ".*"),
        states(items, scope, failed),
        stamp,
        rates,
        total,
        "{{backend}}" if backend else "All workers",
        link,
        "Current checkpoint dispositions. Reuse contributes to coverage. The throughput chart counts newly completed units.",
        eta,
    )


# The collector publishes a single access-scoped inventory and its accepted profile union.
GEOMETRY_EXPORTER = 'job="proxmox-node-exporter",instance="pumped-piglet"'


def geo_metric(name, labels=""):
    return select("photo_geometry_" + name, ",".join(filter(None, (GEOMETRY_EXPORTER, labels))))


def geometry_report_gate():
    return (
        f"({geo_metric('scope_fresh')} == 1) and on(job,instance) "
        f"({fresh(geo_metric('snapshot_timestamp_seconds'), 120)}) and on(job,instance) "
        f"({fresh(geo_metric('inventory_timestamp_seconds'), 900)})"
    )


def geometry_fleet_gate():
    return " and on(job,instance) ".join((
        geometry_report_gate(),
        f"({geo_metric('remote_status_known')} == 1)",
        f"({geo_metric('remote_verification_errors')} == 0)",
        f"({geo_metric('compatibility_registry_known')} == 1)",
    ))


def geometry_base_count(pattern):
    sources = geo_metric("sources", f'state=~"{pattern}"')
    return f"sum({sources} and on(job,instance) ({geometry_report_gate()}))"


def geometry_exhausted():
    """Require fresh native scope, a complete fleet union and a known empty backlog."""
    states = geo_metric("sources", 'state=~"ready|pending|running|failed|unknown"')
    backlog = geo_metric("sources", 'state=~"pending|running"')
    fleet = geo_metric("fleet_unique_eligible_source_versions")
    by = "by(job,instance)"
    match = " and on(job,instance) "
    return match.join((
        f"({geometry_fleet_gate()})",
        f"({geo_metric('queue_status_unknown')} == 0)",
        f"(count {by} ({states}) == 5)",
        f"(sum {by} ({backlog}) == 0)",
        f"({fleet} == on(job,instance) sum {by} ({states}))",
    ))


def geometry_cold_rate():
    """Read the measured five-minute window while working or after verified exhaustion."""
    match = " and on(job,instance) "
    working = match.join((
        f"({fresh(geo_metric('worker_heartbeat_timestamp_seconds'), 120)})",
        f"({geometry_report_gate()})",
        f"({geo_metric('queue_status_unknown')} == 0)",
    ))
    measured = match.join((
        f"({geo_metric('cold_unique_sources_per_second')} >= 0)",
        f"({geo_metric('rate_window_seconds')} == 300)",
        f"(({working}) or on(job,instance) ({geometry_exhausted()}))",
    ))
    return f"max({measured}) * 60"


def geometry():
    """Fleet coverage and base processing speed have different source scopes."""
    stamp = f"max({geo_metric('snapshot_timestamp_seconds')})"
    inventory = geometry_base_count(".*")
    fleet = f"max({geo_metric('fleet_unique_eligible_source_versions')} and on(job,instance) ({geometry_fleet_gate()}))"
    done = f"(({fleet}) >= 0) <= ({inventory})"
    rate = geometry_cold_rate()
    pending = geometry_base_count("pending|running")
    failed_sources = geo_metric("sources", 'state="failed"')
    failed = (f"max({failed_sources} and on(job,instance) "
              f"({geo_metric('queue_status_unknown')} == 0) and on(job,instance) ({geometry_report_gate()}))")
    eta = f"((({pending}) > 0) * 60 / (({rate}) > 0)) or on() (max({geometry_exhausted()}) * 0)"
    return Work(
        "geometry", "Photo body joints", "photos", done, f"({inventory}) - ({done})",
        inventory, failed, stamp, rate, geometry_base_count("ready"),
        "Selected base profile", HOME + "?viewPanel=9148",
        "Fleet coverage counts each current source/version once across the base and accepted remote profiles. "
        "The remainder includes every inventory source/version outside that union. Failures count explicit failed base jobs. "
        "The rate and nonzero drain estimate use the base queue. Zero drain requires verified fleet completion. "
        "The base-only history predates fleet observation. An absent fleet proof leaves a gap.",
        eta, freshness_label="Last observation",
    )


def workloads():
    group = stage(
        "actions", "Group actions", "photos", "library-group-actions", GROUP, True
    )
    face = stage(
        "faces",
        "Life stage and action",
        "faces",
        "library-face-observations",
        HOME + "?viewPanel=273",
        True,
    )
    ocr = stage(
        "ocr", "OCR tags", "photos", "library-ocr-tags", HOME + "?viewPanel=254"
    )
    video_stamp = maximum(VIDEO + "progress_timestamp_seconds", HOUSE)
    whole_video_scenario = maximum(
        VIDEO + "conditional_seconds_remaining",
        HOUSE + ',stratum="whole_library",basis="stratum_weighted",objective="terminal_disposition"',
    )
    video = Work(
        "video",
        "Video joints and tracks",
        "videos",
        states(VIDEO + "items", HOUSE, "complete|reused"),
        states(VIDEO + "items", HOUSE, "pending|running|blocked_source"),
        maximum(VIDEO + "eligible", HOUSE),
        states(VIDEO + "items", HOUSE, "failed|withheld_metadata"),
        video_stamp,
        paced(
            select(VIDEO + "completed_by_backend", HOUSE),
            maximum(VIDEO + "exporter_timestamp_seconds", HOUSE),
            "backend",
        ),
        "max by(backend) (" + select(VIDEO + "completed_by_backend", HOUSE) + ")",
        "{{backend}}",
        HOME + "?viewPanel=9107",
        "Household video inventory. Blocked sources remain in the remainder. Diagnostic and cached trial partitions do not count as household video coverage.",
        eta=(f"({whole_video_scenario} >= 0) and on() "
             f"({fresh(maximum(VIDEO + 'exporter_timestamp_seconds', HOUSE), 90)})"),
        unavailable="Awaiting source and rate",
    )
    part = "knowledge_index_participant_"
    ps = maximum(part + "updated_timestamp_seconds")
    scanned = select(part + "photos", 'state="scanned"')
    participant = Work(
        "participants",
        "Participant linking",
        "photos",
        f"max({scanned})",
        maximum(part + "photos", 'state="remaining"'),
        maximum(part + "photos", 'state="total"'),
        maximum(part + "photos", 'state="failed"'),
        ps,
        paced(scanned, ps),
        f"max({scanned})",
        "Combined · photos scanned",
        HOME + "?viewPanel=254",
        "Counts scanned photos. Confirmed and unresolved participant mentions are separate units. Backend-specific useful saves are unavailable.",
    )
    saved = "knowledge_index_saved_action_photos"
    saved_stamp = maximum("knowledge_index_saved_action_updated_timestamp_seconds")
    saved_scope = 'backend="saved-evidence",state="reused"'
    saved_total = "max by(backend) (" + select(saved, saved_scope) + ")"
    reuse = Work(
        "reuse",
        "Saved-action reuse",
        "photos",
        f"sum({saved_total})",
        "",
        "",
        "",
        saved_stamp,
        paced(select(saved, saved_scope), saved_stamp, "backend"),
        saved_total,
        "{{backend}}",
        GROUP,
        "Compatible saved face observations reused by the action path. A scoped eligible denominator and failed set are not published by this counter.",
        unavailable="No residual scope",
        freshness_label="Last observation",
    )
    age = "knowledge_index_photo_age_tag_faces"
    ag = maximum(PHOTO + "updated_timestamp_seconds", 'stage="library-age-tag-refresh"')
    agework = Work(
        "age",
        "Age-tag refresh",
        "faces",
        maximum(age, 'scope="latest",measure="scanned_faces"'),
        "",
        maximum(age, 'scope="latest",measure="scanned_faces"'),
        maximum(age, 'scope="latest",measure="evidence_unknown"'),
        ag,
        "",
        "",
        "All workers",
        HOME + "?viewPanel=254&var-photo_stage=library-age-tag-refresh",
        "A completed metadata refresh. Scanned includes visual-only and unknown results. The withheld card counts insufficient evidence. A fixed snapshot is not a live completion counter.",
        unavailable="Completed snapshot",
        freshness_label="Last refresh",
    )
    plan = "knowledge_index_action_plan_"
    planned = Work(
        "planner",
        "Residual action planning",
        "photos",
        maximum(plan + "photos", 'scope="scanned"'),
        maximum(plan + "photos", 'scope="residual"'),
        maximum(plan + "photos", 'scope="pending"'),
        "",
        maximum(plan + "cutoff_timestamp_seconds"),
        "",
        "",
        "All workers",
        GROUP,
        "Frozen planner cutoff: the first count is photos scanned and the remainder is photos requiring further action evidence. Scanning a photo does not complete its residual actions.",
        unavailable="Snapshot only",
        freshness_label="Plan cutoff age",
    )
    return [geometry(), group, video, participant, face, reuse, planned, ocr, agework]


STAT_TITLES = (
    "Done or reused",
    "Remaining",
    "Completion",
    "Failed or withheld",
    "Drain estimate",
    "Last progress",
)
STAT_UNITS = ("locale", "locale", "percent", "locale", "s", "s")


def indicators(w):
    pct = f"100 * ({w.done}) / (({w.scope}) > 0)" if w.done and w.scope else ""
    return (
        w.done,
        w.remaining,
        pct,
        w.failed,
        w.eta,
        "time() - (" + w.stamp + ")" if w.stamp else "",
    )


def quantity(expr):
    """Explicitly surface a missing scalar in stat panels; never use this on history."""
    return f"({expr}) or on() vector(-1)" if expr else "vector(-1)"


def stat_card(
    panel,
    ident,
    title,
    targets,
    x,
    y,
    unit,
    description,
    link,
    width=4,
    missing="Unavailable",
):
    p = panel(
        "stat",
        title,
        [(quantity(q), name) for q, name in targets],
        x,
        y,
        width,
        5,
        unit=unit,
        decimals=1 if unit == "percent" else 0,
        description=description,
        extra={
            "links": [{"title": "Workload details", "url": link}],
            "options": {
                "reduceOptions": {"calcs": ["lastNotNull"]},
                "graphMode": "none",
                "textMode": "value_and_name",
                "colorMode": "value",
                "orientation": "vertical",
            },
        },
    )
    p["id"] = ident
    p["fieldConfig"]["defaults"].update(
        noValue=missing,
        mappings=[
            {"type": "value", "options": {"-1": {"text": missing, "color": "text"}}}
        ],
    )
    for t in p["targets"]:
        t.update(instant=True, range=False)
    return p


def chart(series, ident, title, queries, x, y, unit, description, link):
    p = series(title, queries, x, y, w=12, h=8, unit=unit, description=description)
    p.update(id=ident, links=[{"title": "Workload details", "url": link}])
    p["fieldConfig"]["defaults"]["custom"] = {"spanNulls": False}
    p["options"]["legend"].update(displayMode="list", placement="bottom")
    if unit == "percent":
        p["fieldConfig"]["defaults"].update(min=0, max=100)
    return p


def photo_layout(section, template, *, preserve_titles=False):
    """Use the actual photo row for the eight primary panels; keep native data bindings."""
    row_y = section[0]["gridPos"]["y"]
    template_y = template[0]["gridPos"]["y"]
    for position, (panel, original) in enumerate(zip(section[1:9], template[1:9])):
        if not preserve_titles:
            # Reported producer windows vary by workload.
            panel["title"] = original["title"].split(" (")[0] if position == 6 else original["title"]
        grid = dict(original["gridPos"])
        grid["y"] += row_y - template_y
        panel["gridPos"] = grid
        panel["options"] = deepcopy(original["options"])
        if position == 5:
            for field in ("thresholds","color"):
                panel["fieldConfig"]["defaults"][field] = deepcopy(original["fieldConfig"]["defaults"][field])
    return section


def remote_geometry_series(metric, accepted_only=False):
    labels = 'compatibility="accepted"' if accepted_only else ""
    raw = geo_metric(metric, labels)
    gate = geometry_fleet_gate() if accepted_only else (
        f"{geometry_report_gate()} and on(job,instance) ({geo_metric('remote_status_known')} == 1) "
        f"and on(job,instance) ({geo_metric('remote_verification_errors')} == 0)"
    )
    return f'label_replace(({raw} and on(job,instance) ({gate})), "profile_short","$1","profile","(.{{8}}).*")'


def result_targets(work, cumulative=False):
    expression = work.totals if cumulative else work.rates
    if work.key == "geometry":
        return [
            (expression, "Mac CPU · selected base"),
            (remote_geometry_series("remote_verified_outputs" if cumulative else "remote_cold_unique_sources_per_second", True)
             + ("" if cumulative else " * 60"), "{{backend}} · accepted profile {{profile_short}}"),
        ]
    if work.key == "caption" and cumulative:
        return [(expression, "All workers · captions verified in Immich")]
    return [(expression or EMPTY, work.legend)]


def mini(panel, row, series, w, start, y, template):
    head = row(f"{w.title} · {w.unit}", y)
    head.update(id=start, collapsed=False)
    opts = []
    titles = ("Fleet processed", "Fleet remaining", "Fleet completion", "Base failed jobs",
              "Base queue drain estimate", "Last observation") if w.key == "geometry" else STAT_TITLES
    for i, (q, title, unit) in enumerate(zip(indicators(w), titles, STAT_UNITS)):
        title = w.freshness_label if i == 5 else title
        opts.append(
            stat_card(
                panel,
                start + 1 + i,
                title,
                [(q, w.unit if i < 2 or i == 3 else w.title)],
                i * 4,
                y + 1,
                unit,
                w.notes,
                w.link,
                missing=w.unavailable if i == 4 else "Unavailable",
            )
        )
    for i, (metric, title, unit) in enumerate(
        (
            (w.rates, "Useful outputs per minute", f"suffix: {w.unit}/min"),
            (w.totals, "Cumulative output", f"suffix: {w.unit}"),
        )
    ):
        targets = result_targets(w, cumulative=bool(i))
        if w.key == "geometry" and i == 1:
            targets.append((w.done, "Accepted fleet union · unique source/versions"))
        opts.append(
            chart(
                series,
                start + 7 + i,
                title,
                targets,
                i * 12,
                y + 6,
                unit,
                w.notes
                + " No line means this stage has no eligible samples for the selected window.",
                w.link,
            )
        )
    if w.key == "geometry":
        outputs = remote_geometry_series("remote_verified_outputs")
        opts.append(chart(series, start+9, "Verified remote outputs by source node and profile",
                          [(outputs, "{{backend}} · {{compatibility}} · {{profile_short}}")], 0, y+12,
                          "suffix: photos", "Each line counts verified source/versions for its node and profile. "
                          "The same source can occur on more than one line. Fleet coverage uses the deduplicated accepted union.", w.link))
        opts.append(stat_card(panel, start+10, "Fleet accounting · current inventory",
                              [(w.scope, "Inventory · source/versions"),
                               (w.totals, "Selected base · ready"),
                               (w.done, "Fleet · accepted unique"),
                               (f"max({geo_metric('fleet_overlapping_source_versions')} and on(job,instance) ({geometry_fleet_gate()}))", "Overlap · source/versions"),
                               (geometry_base_count("unknown"), "Base disposition unknown"),
                               (f"max({geo_metric('compatible_reused_source_versions')} and on(job,instance) ({geometry_report_gate()}) "
                                f"and on(job,instance) ({geo_metric('queue_status_unknown')} == 0))", "Verified compatible reuse")],
                              12, y+12, "locale", "Overlap counts source/versions credited by multiple accepted contributors. "
                              "Compatible remote reuse can leave the base disposition unknown while the fleet has a verified output. "
                              "Unknown remote proof withholds the union and overlap.",
                              w.link, width=12))
    if w.key == "downstream":
        prefix = "knowledge_index_action_backfill_"
        observed = maximum(prefix + "exporter_observed_timestamp_seconds")
        valid = f" and on() ({maximum(prefix+'incremental_readback_success')} == 1) and on() ({fresh(observed)})"
        opts.append(stat_card(panel, start+9, "Retained local projection", [
            (maximum(prefix+"incremental_sources")+valid, "Sources"),
            (maximum(prefix+"incremental_video_sources")+valid, "Video sources"),
            (maximum(prefix+"incremental_rows")+valid, "Evidence rows"),
        ], 0, y+12, "locale", "Independent local SQLite readback including the historical bootstrap. "
           "Retained sources and rows have different units and may include sources requiring access revalidation.", w.link, width=12))
    if not w.rates or not w.totals:
        note = panel("text", "Backend history availability", [], 0, y+12, 24, 3,
                     extra={"options":{"mode":"markdown","content":w.notes+" The producer has no cumulative per-backend output series for this snapshot."}})
        note["id"] = start+9
        opts.append(note)
    section = photo_layout([head, *opts], template)
    height = max(p["gridPos"]["y"] + p["gridPos"]["h"] for p in section) - y
    return section, height


def other_workloads():
    caption = "knowledge_index_caption_recovery_"
    count = caption + "assets"
    snapshot = maximum(caption + "snapshot_seconds")
    captionwork = Work(
        "caption",
        "Basic-caption recovery",
        "photos",
        states(count, "", "verified|already_described"),
        states(count, "", "pending|generated|queued"),
        states(count, "", ".*"),
        states(count, "", "error|excluded"),
        snapshot,
        "max by(backend) (" + caption + "saved_per_minute)",
        maximum(count, 'state="verified"'),
        "{{backend}}",
        HOME + "?viewPanel=280",
        "Frozen recovery cohort. The rate counts saved answers per backend. Cumulative verification counts Immich readbacks across all workers.",
    )
    audio = "knowledge_index_audio_"
    audio_done = states(
        audio + "jobs", 'stage="audio"', "speech|no_audio|no_speech|skipped"
    )
    audios = Work(
        "audio",
        "Video audio analysis",
        "videos",
        audio_done,
        states(audio + "jobs", 'stage="audio"', "pending|inflight"),
        maximum(audio + "eligible"),
        states(audio + "jobs", 'stage="audio"', "error|uncertain_speech"),
        maximum(audio + "updated_timestamp_seconds"),
        "max by(backend) (rate(knowledge_index_audio_finished_total[15m])) * 60",
        "max by(backend) (knowledge_index_audio_finished_total)",
        "{{backend}}",
        HOME + "?viewPanel=230",
        "Audio dispositions include valid no-audio and no-speech outcomes. Backend charts count completed analysis attempts and may include retries.",
    )
    petscope = 'run="historical-waffles"'

    def petcount(filter):
        return (
            "sum(max by(worker,state) ("
            + select("waffles_jobs", petscope + ',state=~"' + filter + '"')
            + "))"
        )

    petmetric = select("waffles_jobs", petscope + ',state="complete"')
    petstamp = maximum("waffles_queue_report_timestamp_seconds")
    pets = Work(
        "pet",
        "Waffles identification",
        "photos",
        petcount("complete"),
        petcount("pending|running"),
        petcount(".*"),
        petcount("failed"),
        petstamp,
        paced(petmetric, petstamp, "worker"),
        "max by(worker) (" + petmetric + ")",
        "{{worker}}",
        "/d/immich-waffles/waffles-c2b7-immich-pet-tagger?var-run=historical-waffles",
        "Historical Waffles production queue. Test and burst runs are excluded. Completed photo checks include valid negatives.",
    )
    return [captionwork, audios, pets, downstream()]


def downstream():
    prefix = "knowledge_index_action_backfill_"
    observed = maximum(prefix + "exporter_observed_timestamp_seconds")
    checked = maximum(prefix + "incremental_readback_success")
    valid = f"({checked} == 1) and on() ({fresh(observed, 180)})"
    batches = prefix + "incremental_batches"
    stamp = maximum(prefix + "incremental_updated_timestamp_seconds")
    return Work(
        "downstream", "Downstream action backfill · local evidence projection", "batches",
        f"max({batches}) and on() ({valid})", "", "", "", stamp,
        f"({paced(batches, observed)}) and on() ({valid})", f"max({batches}) and on() ({valid})",
        "Local projection · all workers", HOME + "?viewPanel=9292",
        "Each distinct batch is a committed local projection read back from SQLite. "
        "The producer has no measured whole-library execution queue, eligible batch denominator, failure set or backend split. "
        "Saved batches can contain several sources; rows are not canonical publications.",
        unavailable="No measured library queue", freshness_label="Last batch commit",
    )


def host_queries():
    current = fresh(maximum(REPORT))
    return [
        (
            f'100 * (1 - avg by(instance) (rate(node_cpu_seconds_total{{{HOSTS},mode="idle"}}[5m]))) and on(instance) (max by(instance)(up{{{HOSTS}}}) == 1)',
            "{{instance}} CPU",
        ),
        (
            f"max({RTX}) and on() (time() - max(timestamp({RTX})) < 180)",
            "pumped-piglet RTX 3070",
        ),
        (maximum(MAC + "cpu_percent") + " and on() (" + current + ")", "Mac CPU"),
        (maximum(MAC + "gpu_percent") + " and on() (" + current + ")", "Mac GPU"),
    ]


def executive_chart(series, workloads, *, cumulative):
    """Use one numeric axis; each independent series names its own output unit."""
    from enrichment_operator_dashboard import executive_targets

    pairs = executive_targets(workloads, cumulative=cumulative)
    result = chart(
        series, 9121 if cumulative else 9120, "Workload results", pairs,
        12 if cumulative else 0, 5, "short",
        "Each trace identifies its workload, executor and output unit. "
        "The common axis shows numerical counts. Each line uses its workload's own unit and window. "
        "The operator table lists workloads with missing observations.",
        HOME + "?viewPanel=9130",
    )
    result["links"][0]["title"] = "Workload operators"
    result["links"].append({"title": "Group action tuning", "url": GROUP})
    custom = result["fieldConfig"]["defaults"]["custom"]
    custom.update(axisLabel="Outputs" if cumulative else "Outputs/min", axisPlacement="left",
                  stacking={"mode": "none", "group": "A"})
    for i, target in enumerate(result["targets"]):
        # The generator's single-letter defaults stop at Z. Keep stable valid refs
        # for executive inventories that grow past 26 workload/executor traces.
        target["refId"] = f"W{i+1}"
    return result


def top(panel, row, series, works, template):
    from enrichment_operator_dashboard import operator_table

    first = row("Executive summary · enrichment and compute", 0)
    first["id"] = 9100
    result = [first]
    leaders = [w for w in works if w.key in ("geometry", "video", "actions")]
    photo = next(w for w in leaders if w.key == "geometry")
    titles = (
        "Saved or reused",
        "Remaining or blocked",
        "Completion",
        "Failed or withheld",
        "Drain estimate",
        "Report age",
    )
    for i, title in enumerate(titles):
        qs = [
            (
                indicators(w)[i],
                {
                    "actions": "Actions",
                    "geometry": "Photo joints · " + ("base" if i in (3, 4) else "fleet" if i in (0, 1, 2) else "report"),
                    "video": "Video · provisional serial scenario" if i == 4 else "Video motion",
                }[w.key]
                + ((" · " + w.unit) if i in (0, 1, 3) else ""),
            )
            for w in leaders
        ]
        result.append(
            stat_card(
                panel,
                9101 + i,
                title,
                qs,
                4 * i,
                1,
                STAT_UNITS[i],
                ("Video models the whole-library time to a terminal disposition, including withheld outcomes. "
                 "The serial scenario uses size and duration assumptions for unqualified strata. "
                 "Photo reads the base queue rate, or reports zero after verified fleet completion."
                 if i == 4 else "One value per workload in its native unit. Completion uses that workload’s own eligible scope. Expand its row for the exact accounting and evidence."),
                HOME + "?viewPanel=9100",
            )
        )
    result.extend(executive_chart(series, works, cumulative=c) for c in (False, True))
    photo_layout(result, template)
    result.append(
        chart(
            series,
            9107,
            "Progress by workload",
            [(indicators(w)[2], "Photo joints · accepted fleet" if w.key == "geometry" else w.title) for w in leaders if indicators(w)[2]]
            + [(f"100 * ({photo.totals}) / (({photo.scope}) > 0)", "Photo joints · selected base")],
            0,
            6,
            "percent",
            "Each series uses its own denominator. Closed and retained scopes are identified on the workload rows.",
            HOME + "?viewPanel=9100",
        )
    )
    result.append(
        chart(
            series,
            9108,
            "Physical CPU and GPU utilization",
            host_queries(),
            12,
            6,
            "percent",
            "Host CPU is non-idle time over five minutes on physical Proxmox hosts. The Mac sample spans one second. GPU lines measure physical device activity shared by all callers. Missing observations leave gaps. Guest CPU is excluded to prevent double-counting.",
            HOME + "?viewPanel=9108",
        )
    )
    gst = maximum(
        PHOTO + "backend_observed_timestamp_seconds", 'stage="library-group-actions"'
    )
    usage = [
        (
            maximum(
                PHOTO + "backend_running",
                'stage="library-group-actions",backend="' + b + '"',
            )
            + " and on() ("
            + fresh(gst)
            + ")",
            label,
        )
        for b, label in (
            ("mac-metal", "Photo actions · Mac busy"),
            ("rtx3070", "Photo actions · RTX busy"),
        )
    ]
    # Current occupancy comes from the household producer's checked process receipt.
    # Queue registrations, cached trials and absent worker observations give no worker count.
    household = HOUSE + ',backend="mac-cpu"'
    observed = maximum(VIDEO + "exporter_timestamp_seconds", HOUSE)
    state = maximum(VIDEO + "worker_state", HOUSE + ',state=~"active_library_batch|closed_library_batch"')
    usage.append((f"{maximum(VIDEO+'active_workers', household)} and on() ({state} == 1) and on() ({fresh(observed, 90)})",
                  "Household video · Mac CPU alive"))
    result.append(
        stat_card(
            panel,
            9109,
            "Workers in use",
            usage,
            0,
            14,
            "short",
            "Photo counts are claimed group-action jobs, including request preparation and model waits. The household video producer checks open process receipts within 30 seconds or verifies all workers were reaped. The dashboard requires a fresh household export and a recognized batch state. Missing occupancy displays Unavailable.",
            GROUP,
            width=8,
        )
    )
    reasons = [
        (
            maximum(VIDEO + "items", HOUSE + ',state="blocked_source"')
            + " and on() ("
            + fresh(maximum(VIDEO + "exporter_timestamp_seconds", HOUSE), 300)
            + ")",
            "Videos · blocked on source",
        ),
        (
            maximum(MAC + "memory_pressure_level")
            + " and on() ("
            + fresh(maximum(REPORT))
            + ")",
            "Mac pressure · 1 normal, 2 warning, 4 critical",
        ),
        (
            "time() - "
            + maximum(
                VIDEO + "trial_guard_stop_timestamp_seconds",
                TRIAL + ',reason="memory_pressure"',
            ),
            "Last memory guard stop · seconds ago",
        ),
    ]
    result.append(
        stat_card(
            panel,
            9110,
            "Observed limits and guard history",
            reasons,
            8,
            14,
            "none",
            "A blocked-source count identifies a dependency. Pressure is a host warning. A previous guard stop is historical. Neither establishes the cause of current spare capacity.",
            HOME + "?viewPanel=9110",
            width=8,
        )
    )
    info = panel(
        "text",
        "Capacity policy and interpretation",
        [],
        16,
        14,
        8,
        5,
        extra={
            "options": {
                "mode": "markdown",
                "content": "Photo actions have a documented floor of **3 Mac Metal + 3 RTX** workers and a separate **1 Mac participant** reservation. These are policy settings. [Inspect photo allocation and timing]("
                + GROUP
                + ").\n\nSpare time in a hardware sample does not establish allocatable capacity. See host-specific measurements and limits below.",
            }
        },
    )
    info["id"] = 9111
    limits = panel(
        "text",
        "What limits each node?",
        [],
        0,
        19,
        12,
        6,
        extra={
            "options": {
                "mode": "markdown",
                "content": "| Node / hardware | What the evidence supports |\n|---|---|\n"
                "| Mac CPU · photo joints | The panel alongside shows the share of measured worker time spent reading inputs. This includes source I/O wait, without a disk saturation claim. |\n"
                "| Mac CPU · video | Blocked-source count and last guard stop above identify the runtime and time of the observation. A past stop does not explain today’s idle cores. |\n"
                "| Mac Metal / piglet RTX | Active action jobs can wait inside a configured lane. Remaining unused device time has no current measured per-caller cause. |\n"
                "| Other physical nodes | CPU utilization is observed. Shared-load attribution and allocatable headroom remain unknown. Missing or offline devices have no utilization sample. |",
            }
        },
    )
    limits["id"] = 9112
    gs = maximum("photo_geometry_snapshot_timestamp_seconds")
    gw = maximum("photo_geometry_worker_heartbeat_timestamp_seconds")
    scoped = " and on() (" + fresh(gs, 120) + ") and on() (max(photo_geometry_scope_fresh) == 1)"
    qualified = scoped + " and on() (" + fresh(gw, 120) + ")"
    geo_queries = [
        (
            maximum("photo_geometry_source_read_fraction") + " * 100" + qualified,
            "Reading inputs · % of measured worker time",
        ),
        (
            maximum("photo_geometry_source_read_window_seconds") + qualified,
            "Input read · summed worker s",
        ),
        (
            maximum("photo_geometry_rate_window_seconds") + scoped,
            "Observation window · s",
        ),
        (
            maximum("photo_geometry_worker_status_unknown") + scoped,
            "Workers with unknown status",
        ),
        (
            maximum("photo_geometry_baseline_active_workers") + qualified,
            "Verified active baseline workers",
        ),
        (
            maximum("photo_geometry_increment_active_workers") + qualified,
            "Verified active additional workers",
        ),
        ("time() - " + gs, "Observation age · s"),
    ]
    share = stat_card(
        panel,
        9113,
        "Photo joints · source and worker sample",
        geo_queries,
        12,
        19,
        "none",
        "For attempts that finished in the observation window, input-read time is summed across workers and divided by their summed job time. Concurrent workers can accumulate more seconds than the observation window. The worker-status count includes missing, invalid or stale process evidence. Active counts require a current heartbeat; stale scope or telemetry displays Unavailable. Disk saturation requires independent device evidence.",
        HOME + "?viewPanel=9108",
        width=12,
    )
    table_y = max(p["gridPos"]["y"] + p["gridPos"]["h"] for p in result[:9])
    operators = operator_table(panel, works, y=table_y)
    extra = result[9:] + [info, limits, share]
    for item in extra:
        item["gridPos"]["y"] += 6 + operators["gridPos"]["h"]
    return result[:9] + [operators] + extra


def prepend(layout, panel, row, series, shift, template):
    works = workloads() + other_workloads()
    overview = top(panel, row, series, works, template)
    y = max(p["gridPos"]["y"] + p["gridPos"]["h"] for p in overview)
    has_video_row = any(
        p["id"] == 301 and p["type"] == "row"
        for p in layout
    )
    for i, w in enumerate(works):
        if w.key == "video" and has_video_row:
            continue
        items, h = mini(
            panel,
            row,
            series,
            w,
            9140 + i * 12,
            y,
            template=template,
        )
        y += h
        overview.extend(items)
    return overview + shift(layout, y)
