"""Render the video overview using the same six-card/two-chart photo layout.

This consumes checkpoint-derived aggregate metrics. It does not create evidence,
start workers or count diagnostics as production highlights.
"""

from typing import Any, Callable

PREFIX = "knowledge_index_video_"
SELECT = 'instance=~"$instance"'
HOUSE = SELECT + ',scope="household_library",stage="temporal_evidence"'
DIAG = SELECT + ',scope="five_match_videos",stage="joint_diagnostic"'
TRIAL = SELECT + ',scope="cached_partition_trial",stage="person_joint"'


def metric(name: str, selector: str) -> str:
    return PREFIX + name + "{" + selector + "}"


def counts(name: str, selector: str, states: str) -> str:
    selected = selector + f',state=~"{states}"'
    return f'sum by(stage) (max by(stage,state) ({metric(name, selected)}))'


def union(*expressions: str) -> str:
    return " or ".join("(" + expression + ")" for expression in expressions)


def accepted_rate(selector: str) -> str:
    """One native acceptance window, shared by household and executive charts."""
    values = metric("saved_outputs_per_second", selector + ',basis="accepted_window",window_seconds="900"')
    available = metric("saved_output_rate_available", selector)
    stamp = metric("exporter_timestamp_seconds", selector)
    return (f'(max by(stage,backend) ({values}) * 60) and on() (max({available}) == 1) '
            f'and on() (max({stamp}) > time() - 90) and on() (max({stamp}) <= time() + 5)')


def build(panel: Callable[..., dict[str, Any]], row: Callable[..., dict[str, Any]], stat: Callable[..., dict[str, Any]], series: Callable[..., dict[str, Any]]) -> list[dict[str, Any]]:
    """Allocate new IDs after existing panels; positions form an independent row."""
    retained = f'max by(stage) (label_replace({metric("trial_retained_partitions", TRIAL)}, "stage", "retained_person_partitions", "stage", ".*"))'
    retained_scope = f'max by(stage) (label_replace({metric("trial_scope_total", TRIAL)}, "stage", "retained_person_partitions", "stage", ".*"))'
    fresh = f'max({metric("exporter_timestamp_seconds", HOUSE)}) > time() - 90'
    def current(expression: str) -> str:
        return f'({expression}) and on() ({fresh})'
    done = union(counts("items", HOUSE, "complete|reused"),
                 counts("diagnostic_items", DIAG, "complete|reused"),
                 counts("trial_items", TRIAL, "complete"), retained)
    pending = union(counts("items", HOUSE, "pending|running|blocked_source"),
                    counts("diagnostic_items", DIAG, "pending|running"),
                    counts("trial_items", TRIAL, "pending|running"))
    pending = current(pending)
    scope = union(f'max by(stage) ({metric("eligible", HOUSE)})',
                  f'max by(stage) ({metric("diagnostic_scope_total", DIAG)})',
                  f'max by(stage) ({metric("trial_scope_total", TRIAL)})', retained_scope)
    failures = union(counts("items", HOUSE, "failed|withheld_metadata"),
                     counts("diagnostic_items", DIAG, "failed|withheld"),
                     counts("trial_items", TRIAL, "stopped_or_failed|withheld"))
    age = union(f'time() - max by(stage) ({metric("progress_timestamp_seconds", HOUSE)})',
                f'time() - max by(stage) ({metric("diagnostic_end_timestamp_seconds", DIAG)})',
                f'time() - max by(stage) ({metric("trial_last_durable_progress_timestamp_seconds", TRIAL)})')
    whole_selector = HOUSE + ',stratum="whole_library",basis="stratum_weighted",objective="terminal_disposition"'
    whole = metric("conditional_seconds_remaining", whole_selector)
    unknown_whole = f'(max({metric("eta_available", HOUSE)}) == 0) unless on() max({whole})'
    eta_terms = [f'label_replace(({unknown_whole}) - 4, "stage", "Whole library", "", "")',
                 current(f'label_replace(max({whole}), "stage", "Whole library · serial scenario", "", "")')]
    for basis, label in (("active_cycles", "Eligible short · serial active"), ("elapsed_window", "Eligible short · serial elapsed")):
        selector = HOUSE + f',stratum="short_bounded",objective="terminal_disposition",basis="{basis}"'
        estimate = metric("conditional_seconds_remaining", selector)
        eta_terms.append(current(f'label_replace(max({estimate}), "stage", "{label}", "", "")'))
    eta = union(*eta_terms)
    items = [row("Video processing · household library temporal evidence", 0)]
    common = "Units are separate: household videos, closed diagnostic videos, and current trial partitions. These are evidence-stage saves, not reviewed highlights or canonical publication."
    cards = [
        ("Items complete or reused", done, "locale", common),
        ("Items queued, running or blocked", pending, "locale", "Includes source-blocked household jobs. Current queue/occupancy is withheld if exporter age exceeds 90 seconds; missing is not zero. Trial partitions and closed diagnostic videos retain separate scopes. " + common),
        ("Stage completion", f'({done}) / on(stage) ({scope} > 0)', "percentunit", "Complete/reused over the registered stage scope, including failed/withheld. Unknown scope is unavailable, never 100%. " + common),
        ("Failed or withheld", failures, "locale", "Known dispositions only; missing telemetry remains unavailable. " + common),
        ("Time to drain queue", eta, "s", "Whole-library value, when supplied, is a provisional size/runtime-weighted scenario, including unmeasured strata; otherwise unavailable. It predicts terminal disposition, not verified usable coverage. Eligible-short values use active_cycles or elapsed_window including gaps, for positive duration <=31,000ms and size <=67,108,864 bytes. Assumes source/profile mix and renewed allowance, not a calendar commitment. See method, coverage, cutoff and constraints below."),
        ("Last durable progress", age, "s", "Queue registration/progress, diagnostic finish and last durable trial save have distinct meanings. This is not exporter heartbeat; old closed-batch times remain visible."),
    ]
    for index, (title, expr, unit, description) in enumerate(cards):
        p = stat(title, expr, index * 4, 1, w=4, h=6, unit=unit, legend="{{stage}}",
                 description=description, decimals=1 if unit == "percentunit" or title == "Time to drain queue" else 0,
                 extra_opts={"textMode": "value_and_name", "orientation": "vertical"})
        p["targets"][0].update(instant=True, range=False)
        p["fieldConfig"]["defaults"]["noValue"] = "Unavailable · no current report"
        if title == "Time to drain queue":
            p["fieldConfig"]["defaults"]["mappings"] = [{"type": "value", "options": {
                "-4": {"text": "Unavailable", "color": "orange"},
                "-1": {"text": "Bounded trial · ETA unavailable", "color": "orange"},
                "-2": {"text": "Closed diagnostic batch", "color": "blue"},
                "-3": {"text": "Closed trial · ETA unavailable", "color": "blue"},
            }}]
        if title == "Last durable progress":
            p["fieldConfig"]["defaults"]["thresholds"] = {"mode": "absolute", "steps": [
                {"color": "green", "value": None}, {"color": "orange", "value": 180}, {"color": "red", "value": 600}]}
        items.append(p)
    saved = metric("completed_by_backend", SELECT)
    closed_rate = f'max by(stage,backend) ({metric("completed_by_backend", DIAG)}) / max by(stage,backend) ({metric("diagnostic_wall_seconds", DIAG)} > 0) * 60'
    trial_rate = f'max by(stage,backend) ({metric("completed_by_backend", TRIAL)}) / max by(stage,backend) ({metric("trial_elapsed_seconds", TRIAL)} > 0) * 60'
    historical_saved = metric("completed_by_backend", SELECT + ',scope!="household_library"')
    rate = f'max by(stage,backend) (clamp_min(deriv({historical_saved}[15m]), 0) and (changes({historical_saved}[15m]) >= 2) and (resets({historical_saved}[15m]) == 0)) * 60'
    items.extend([
        series("Results saved per minute by backend", [(accepted_rate(HOUSE), "Library videos · {{backend}} · original accepted 15 min"), (rate, "{{stage}} · {{backend}} · diagnostic rolling 15 min"), (closed_rate, "{{stage}} · {{backend}} · closed batch average"), (trial_rate, "{{stage}} · {{backend}} · trial elapsed average")], 0, 7, 12, 8, decimals=2,
               description="Household new saves use original native acceptance times in a fixed 15-minute window and preserve unknown-executor contributions when native acceptance time is known; missing/invalid times withhold the complete window. Attribution migration is not new work. Other-scope rolling slopes need two observed advances; closed diagnostic and elapsed trial averages are explicitly named reference series, not live rolling rates or a fleet ETA. Compatible reuse and model-call counts are excluded."),
        series("Results saved by backend", [(f'max by(stage,backend) ({saved})', "{{stage}} · {{backend}}")], 12, 7, 12, 8, unit="locale",
               description="Deduplicated new saves per stage and backend, not summed across stage units. Closed five-video diagnostics and trial partitions are not additional unique library videos or confirmed highlights."),
    ])
    status = (
        "**Scope:** `temporal_evidence` = authenticated household-video inventory; `joint_diagnostic` = closed five-Cricket-video batch; "
        "`person_joint` = bounded cached-partition trial; `retained_person_partitions` = saved person-stage partitions from that trial, not completed joints. Their denominators differ. **No reviewed four/six/wicket or canonical-publication completion is claimed.**\n\n"
        "The queue can be source-blocked while a cached trial runs. Current queue/worker occupancy requires an exporter report within 90 seconds; historical batch counts retain their as-of timestamps. Missing values mean unavailable, not zero. "
        "Fifteen-minute rate needs two observed advances; short/closed runs can lack enough history. The whole-library projection estimates queue drain; time to usable evidence for every video is still unknown. Eligible-short conditional projections and their measured denominators/constraints appear below. "
        "The diagnostic finish is a closed snapshot, not a live worker heartbeat. Reserved photo/GPU floors are not released by idle video workers."
    )
    items.append(panel("text", "Video scope, modes and unavailable measurements", [], 0, 15, 24, 4,
                       extra={"options": {"mode": "markdown", "content": status}}))
    def detail(title: str, targets: list[tuple[str, str]], x: int, y: int, width: int = 8, unit: str = "none", description: str = "") -> dict[str, Any]:
        p = panel("stat", title, targets, x, y, width, 5, unit=unit,
                  extra={"options": {"textMode": "value_and_name", "graphMode": "none", "orientation": "vertical", "reduceOptions": {"calcs": ["lastNotNull"]}}}, description=description)
        p["fieldConfig"]["defaults"]["noValue"] = "Unavailable · no current report"
        for target in p["targets"]:
            target.update(instant=True, range=False)
        return p
    def maximum(name: str, selector: str = TRIAL) -> str:
        return f'max({metric(name, selector)})'
    items.extend([
        detail("Cached trial · requested / alive / CPU observed", [(maximum("trial_initial_workers"), "Initial requested contexts"), (maximum("desired_workers"), "Retry requested contexts"), (current(maximum("active_workers")), "Alive worker processes"), (current(maximum("trial_cpu_active_workers")), "CPU-advancing workers"), (current(maximum("trial_closed")), "Trial state")], 0, 19,
               description="Initial/retry requests are historical settings; alive/CPU advancement require an exporter report within 90 seconds plus producer-side receipt freshness. Stale current occupancy is unavailable, never zero. These are video workers, not physical cores or photo/GPU reservations."),
        detail("Report freshness · exporter / inventory", [(f'time() - {maximum("exporter_timestamp_seconds", HOUSE)}', "Exporter report age"), (f'time() - {maximum("inventory_timestamp_seconds", HOUSE)}', "Inventory snapshot age"), (f'time() - {maximum("trial_progress_timestamp_seconds")}', "Trial process observation age")], 8, 19, unit="s",
               description="Independent timestamps; a fresh exporter can report an old inventory or a closed run. Check these before using any occupancy value."),
        detail("Cached trial · partitions / source coverage", [(maximum("trial_scope_total"), "Registered partitions"), (maximum("trial_unique_sources"), "Previously exposed video sources"), (maximum("trial_verified_source_seconds"), "Completed requested interval seconds")], 16, 19,
               description="Partition completion is not additional unique source coverage. Requested interval seconds describe sampled processing, not continuous semantic coverage. Seconds are separate, never added to counts."),
        detail("Stored diagnostic evidence · distinct units", [(f'max by(unit) ({metric("evidence", DIAG)})', "{{unit}}")], 0, 24, width=12,
               description="Frame samples, person occurrences, poses and motion-known/unknown are separately labeled units, not final highlight counts."),
        detail("Library queue · actual states", [(current(f'max by(state) ({metric("items", HOUSE)})'), "{{state}}")], 12, 24, width=12,
               description="Source blocked, metadata withheld, pending, running, reused, complete and failed remain distinct."),
    ])
    items[1].setdefault('links', []).insert(0, {'title': 'Live pipeline', 'url': '/d/household-video-flow'})
    from .cycle_dashboard import build as cycle_details
    items.extend(cycle_details(detail, panel))
    from .pipeline_dashboard import build as pipeline_details
    items.extend(pipeline_details(detail, panel))
    from .source_policy_dashboard import build as source_policy_details
    items.extend(source_policy_details(detail, panel))
    for item in items:
        if item["title"] == "Cached trial · requested / alive / CPU observed":
            item["fieldConfig"]["overrides"].append({"matcher": {"id": "byName", "options": "Trial state"}, "properties": [{"id": "mappings", "value": [{"type": "value", "options": {"0": {"text": "Open"}, "1": {"text": "Closed"}}}]}]})
        if item["type"] != "row":
            item["transformations"] = [{"id": "renameByRegex", "options": {"regex": "^" + stage + "(.*)$", "renamePattern": label + "$1"}} for stage, label in [("temporal_evidence", "Library videos"), ("joint_diagnostic", "Closed joint videos"), ("person_joint", "Joint trial partitions"), ("retained_person_partitions", "Retained person partitions")]]
    return items
