"""Present receipt-derived elapsed time without inventing a fleet finish time."""

from typing import Any, Callable

from .dashboard import HOUSE, counts, metric


def build(detail: Callable[..., dict[str, Any]], panel: Callable[..., dict[str, Any]]) -> list[dict[str, Any]]:
    """Append timing details after existing video panels, retaining their IDs."""
    def maximum(name: str, labels: str = "") -> str:
        return f'max({metric(name, HOUSE + labels)})'

    fresh = f'{maximum("exporter_timestamp_seconds")} > time() - 90'

    def current(expression: str) -> str:
        return f'({expression}) and on() ({fresh})'

    conditional = current(maximum("conditional_seconds_remaining", ',stratum="short_bounded",basis="active_cycles",objective="terminal_disposition"'))
    common = "Closed adopted batch wall intervals, not parallel worker-seconds. Reuse, withholdings and failures are not new useful saves. No reviewed highlight or canonical-publication completion is implied."
    items = [
        detail("Eligible short videos · conditional active time", [(conditional, "Terminal drain · active processing time"), (current(maximum("conditional_seconds_remaining", ',stratum="short_bounded",basis="elapsed_window",objective="terminal_disposition"')), "Terminal drain · measured calendar-span pace")], 0, 29, width=8, unit="s",
               description="Remaining eligible-short jobs divided by closed-cycle terminal dispositions per active end-to-end second. Positive duration <=31,000 ms and positive source size <=67,108,864 bytes. Assumes measured mix/profile, current source allowance and available compute. Not calendar time or a guarantee of useful completion. The whole-library scenario below remains based on earlier serial measurements."),
        detail("Serial reference · useful saves vs terminal drain", [(f'max by(basis,objective) ({metric("measured_outputs_per_second", HOUSE)}) * 60', "{{objective}} · {{basis}} / minute")], 8, 29, width=8,
               description="New useful evidence excludes reuse/withholding/failure. Terminal dispositions are new saves plus terminal withholdings/failures; reuse and retried attempts are excluded. Historical measured active-cycle rates exclude administrative idle and failed staging; calendar-span rates below include those costs. " + common),
        detail("Remaining videos · measured-route eligibility", [(current(f'max by(stratum) ({metric("eligible_remaining", HOUSE)})'), "{{stratum}}")], 16, 29, width=8, unit="locale",
               description="Timestamped native queue pending/running/source-blocked jobs partitioned into eligible-short, known long-or-large and metadata-unknown. Eligibility is not successful processing. No extrapolation of the measured short mix to excluded cohorts."),
        detail("Serial reference · measured phase wall time", [(f'max by(phase) ({metric("closed_cycle_seconds", HOUSE)})', "{{phase}}")], 0, 34, width=12, unit="s",
               description="Staging/setup, compute/readback and adoption are disjoint batch-wall phases; end_to_end is their total, not an additional stage to sum. The largest phase identifies where elapsed time was observed, not a proven CPU/network/storage cause. " + common),
        detail("Serial reference · output accounting", [(f'max by(state) ({metric("closed_cycle_outputs", HOUSE)})', "{{state}}"), (maximum("closed_cycle_count"), "Adopted closed batches")], 12, 34, width=12, unit="locale", description=common),
        detail("Timing evidence · window and remainder age", [((maximum("measured_window_start_timestamp_seconds") + " * 1000"), "Measured window start"), ((maximum("measured_window_end_timestamp_seconds") + " * 1000"), "Measured window end"), ((maximum("queue_asof_timestamp_seconds") + " * 1000"), "Remaining-work snapshot")], 0, 39, width=24, unit="dateTimeAsIso",
               description="Closed observations remain historical when the reporter refreshes. The remaining-work snapshot has its own cutoff. Current conditional estimates disappear after exporter age exceeds90 seconds; missing observations are unavailable."),
        detail("Measured time · active, elapsed and administrative idle", [(f'max by(basis) ({metric("measured_window_seconds", HOUSE)})', "{{basis}}"), (f'max by(reason) ({metric("coordination_idle_seconds", HOUSE)})', "{{reason}}")], 0, 44, width=12, unit="s",
               description="Active cycles and elapsed_window are alternative denominators, not additive phases. Elapsed window includes gaps within its start/end. Administrative idle after expiry is separately attributed by coordinator evidence; do not add overlapping intervals. Fresh exporter does not make historical timing current."),
        detail("First activation · legacy ledger reference", [(current(f'max by(kind) ({metric("source_budget_bytes", HOUSE)})'), "{{kind}}")], 12, 44, width=12, unit="bytes",
               description="Charged/reserved lifetime accounting alongside the first-activation cap. The historical cap is not the current rolling-window limit; exceeding it does not imply current denial. Missing/malformed legacy data is unavailable without suppressing queue or ETA reporting."),
        detail("First activation · historical time bounds", [(current(maximum("allowance_hard_end_timestamp_seconds") + " * 1000"), "Hard end"), (current(maximum("latest_dispatch_timestamp_seconds") + " * 1000"), "Latest permitted dispatch"), (current(maximum("renewal_review_timestamp_seconds") + " * 1000"), "Renewal review due")], 0, 49, width=12, unit="dateTimeAsIso",
               description="Historical first-activation times, not current standing-policy authority or expected completion. A passed legacy horizon does not revoke a valid later standing policy. Consult the separately observed current source-policy limits."),
        detail("First activation · configured read cap", [(current(maximum("source_rate_limit_bytes_per_second")), "Source read rate cap")], 12, 49, width=12, unit="Bps",
               description="First-activation configured source ceiling, not the current rolling/instant reader limit, measured transfer speed or proof of network saturation."),
        detail("First activation reference and current library state", [(current(f'max by(owner) ({metric("renewal_owner", HOUSE)})'), "First-activation reviewer"), (f'time() - {maximum("constraint_asof_timestamp_seconds")}', "Constraint observation age (seconds)"), (current(f'time() > bool {maximum("allowance_hard_end_timestamp_seconds")}'), "First-activation time reference"), (current(f'max by(state) ({metric("worker_state", HOUSE)})'), "Library state · {{state}}") ], 0, 54, width=12,
               description="Legacy reviewer/observation age/time horizon remain historical. Current library operating state is independent. The current standing policy, not this old receipt, controls new source reads."),
        detail("Excluded videos · over-bound reasons", [(current(f'max by(reason) ({metric("excluded_remaining", HOUSE)})'), "{{reason}}")], 12, 54, width=12, unit="locale",
               description="Known duration-only, bytes-only and both-bound exclusions partition long_or_large. Missing/nonpositive metadata stays in metadata_unknown instead; excluded work does not disappear from whole-library scope."),
        detail("Whole library · exact done and left", [(current(maximum("eligible")), "Registered videos"), (current(counts("items", HOUSE, "complete|reused")), "Saved or reused videos"), (current(counts("items", HOUSE, "blocked_source|pending|running")), "Videos left to reach disposition"), (current(counts("items", HOUSE, "failed|withheld_metadata")), "Failed or withheld videos")], 0, 59, width=12, unit="locale",
               description="Exact native queue counts. Saved/reused plus remaining plus terminal failure/withholding equals registered scope. Evidence-stage completion is not reviewed Cricket highlights or independently verified canonical publication."),
        detail("Whole library · serial-baseline scenario", [(current(maximum("conditional_seconds_remaining", ',stratum="whole_library",basis="stratum_weighted",objective="terminal_disposition"')), "Size/runtime-weighted · provisional")], 12, 59, width=12, unit="s",
               description="Optional producer projection from measured source-byte, decoded-duration and overhead costs over actual remaining inventory. Calibrated on eight closed short serial cycles; original-source bytes weight staging/setup, attempted video seconds weight compute/readback, and per-source overhead plus observed duty gaps are included. Long/large strata remain empirically unqualified: this is a scenario, not measured fleet throughput, a calendar commitment or successful evidence coverage. Missing model inputs/coverage are unavailable; no short-count-only extrapolation is substituted."),
        panel("text", "Video projection · assumptions and next action", [], 0, 64, 24, 5,
              extra={"options": {"mode": "markdown", "content":
                  "**Active time is not a calendar deadline.** The short-cohort estimate assumes the measured source/profile mix and continued source-byte/rate allowance plus compute availability. Administrative idle after expiry is separate from source/model service time.\n\n"
                  "**Whole-library estimate is a provisional scenario when supplied; otherwise unavailable.** Its size/runtime weighting is separate from the measured short-cohort projection. Longer/larger strata need their own route qualification; a modelled cost is not measured coverage. Terminal drain may include withholding/failure; it does not promise usable evidence for every video.\n\n"
                  "**Operations:** the video implementation owner owns source policy and worker submission; Knowledge Index coordinates shared demand. Reporting never renews an allowance or starts workers. First-activation limits are historical references, separate from the current standing policy. See current source-policy/idle observations before treating an active-time projection as executable."}}),
    ]
    items[10]["fieldConfig"]["overrides"].extend([
        {"matcher": {"id": "byName", "options": "First-activation reviewer"}, "properties": [{"id": "mappings", "value": [{"type": "value", "options": {"1": {"text": "Photo resource owner"}}}]}]},
        {"matcher": {"id": "byName", "options": "First-activation time reference"}, "properties": [{"id": "mappings", "value": [{"type": "value", "options": {"1": {"text": "Historical horizon passed", "color": "orange"}, "0": {"text": "Before historical horizon"}}}]}]},
        {"matcher": {"id": "byName", "options": "Constraint observation age (seconds)"}, "properties": [{"id": "unit", "value": "s"}]},
    ])
    items[10]["fieldConfig"]["overrides"].append({"matcher": {"id": "byRegexp", "options": "^Library state"}, "properties": [{"id": "mappings", "value": [{"type": "value", "options": {"1": {"text": "Recorded operating state"}}}]}]})
    readable = {
        "short_bounded": "Eligible short videos", "long_or_large": "Longer or larger videos",
        "metadata_unknown": "Unknown metadata", "staging_setup": "Staging and setup",
        "compute_readback": "Compute and readback", "adoption": "Adoption and postprocessing",
        "end_to_end": "Total active cycle wall time", "active_cycles": "Active cycle wall time",
        "elapsed_window": "Elapsed measurement span", "expired_interval_no_handoff": "Idle after expiry without handoff",
        "duration_only": "Duration over bound", "bytes_only": "Size over bound", "both": "Duration and size over bounds",
    }
    for index, names in ((2, ("short_bounded", "long_or_large", "metadata_unknown")),
                         (3, ("staging_setup", "compute_readback", "adoption", "end_to_end")),
                         (6, ("active_cycles", "elapsed_window", "expired_interval_no_handoff")),
                         (11, ("duration_only", "bytes_only", "both"))):
        for name in names:
            items[index]["fieldConfig"]["overrides"].append({"matcher": {"id": "byName", "options": name}, "properties": [{"id": "displayName", "value": readable[name]}]})
    for objective, label in (("new_evidence", "New saves"), ("terminal_disposition", "Terminal dispositions")):
        for basis, denominator in (("active_cycles", "active minute"), ("elapsed_window", "elapsed minute including gaps")):
            items[1]["fieldConfig"]["overrides"].append({"matcher": {"id": "byName", "options": f"{objective} · {basis} / minute"}, "properties": [{"id": "displayName", "value": f"{label} / {denominator}"}]})
    return items
