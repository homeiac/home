"""Append pipeline evidence without changing the workload overview or ETA model."""

from typing import Any, Callable

from .dashboard import HOUSE, metric


def build(detail: Callable[..., dict[str, Any]], panel: Callable[..., dict[str, Any]]) -> list[dict[str, Any]]:
    """Use native aggregate observations with independent source freshness."""
    def maximum(name: str, labels: str = "") -> str:
        return f'max({metric(name, HOUSE + labels)})'

    def current(expression: str) -> str:
        return f'({expression}) and on() ({maximum("exporter_timestamp_seconds")} > time() - 90)'

    clocks = f'max by(component) ({metric("pipeline_current_timestamp_seconds", HOUSE)})'

    def observed(expression: str, component: str) -> str:
        clock = maximum("pipeline_current_timestamp_seconds", f',component="{component}"')
        return current(f'({expression}) and on() ({clock} > time() - 30)')

    fresh_status = f'max by(component,reason) ({metric("pipeline_current_observation_available", HOUSE + ",reason=\"fresh\"")})'
    other_status = f'max by(component,reason) ({metric("pipeline_current_observation_available", HOUSE + ",reason!=\"fresh\"")})'
    status = (f'(({fresh_status}) and on(component) ({clocks} > time() - 30)) or ({other_status}) or '
              f'label_replace((({fresh_status}) * 0) and on(component) ({clocks} <= time() - 30), "reason", "stale_at_query", "", "")')
    items = [
        detail("Feeder / consumer overlap · saved observation", [
            (maximum("pipeline_overlap_seconds", ',kind="source_transfer"'), "Source transfer union"),
            (maximum("pipeline_overlap_seconds", ',kind="cold_slot_lifetime"'), "Closed cold-slot lifetime union"),
            (maximum("pipeline_overlap_seconds", ',kind="transfer_and_cold_slot_lifetime"'), "Transfer intersecting cold-slot lifetimes"),
        ], 0, 69, width=12, unit="s", description="Independent saved observation. Interval unions overlap and must not be added. Slot launch-to-return lifetime is not pure CPU/model time. Only completed non-reused slots are included; this is not evidence of sustained throughput improvement or a replacement ETA calibration."),
        detail("Overlap observation · distinct counts", [
            (maximum("pipeline_new_outputs", ',origin="concurrent_feeder"'), "New adoptions · concurrent feeder"),
            (maximum("pipeline_new_outputs", ',origin="previously_buffered"'), "New adoptions · prior buffer"),
            (maximum("pipeline_overlap_peak_slots", ',kind="closed_slot_lifetime"'), "Peak overlapping slot lifetimes"),
        ], 12, 69, width=12, unit="locale", description="These are different units, never a sum. Adoptions already belong to household completion totals. Prior-buffer outputs are not credited to this feeder's new supply. Original CPU samples were lost; CPU-positive sample counts and peak are unavailable, not zero."),
        detail("Pipeline now · ready candidates and active workers", [
            (observed(maximum("pipeline_current_items", ',kind="source_checkpoint_ready_candidates"'), "feeder"), "Source-checkpoint-ready candidates"),
            (observed(maximum("pipeline_current_items", ',kind="active_consumer_workers"'), "consumer"), "Active consumer workers"),
        ], 0, 74, width=12, unit="locale", description="Native feeder ready_sources and consumer active_workers, each requiring its own observation within30 seconds. Ready candidates are current-version source checkpoints, not SQL pending jobs; access/reuse is revalidated before compute. Stale/missing is unavailable; a measured zero stays zero."),
        detail("Pipeline observation availability", [
            (current(status), "{{component}} · {{reason}}"),
            (maximum("pipeline_observation_available"), "Saved reconstructed overlap"),
            (maximum("pipeline_cpu_evidence_available"), "Original CPU sample evidence"),
            (current(maximum("pipeline_current_cpu_observation_available")), "Current CPU progress · not provided"),
        ], 0, 79, width=24, description="Current feeder/consumer availability expires after90 seconds without an exporter report and after30 seconds without native observations. Saved overlap is a separately pinned historical snapshot, not an always-live sampler."),
        detail("Pipeline now · coordinator states", [
            (current(f'(max by(component,state) ({metric("pipeline_current_state", HOUSE)})) and on(component) ({clocks} > time() - 30)'), "{{component}} · {{state}}"),
        ], 12, 74, width=12, description="Reported native phases. Consumer input_wait is a coordinator state, not a count of waiting workers. A feeder stop for a profile change is not proof of a health outage; an old generation's stop reason is not assigned to its successor."),
        detail("Pipeline evidence · actual observation times", [
            (maximum("pipeline_observation_start_timestamp_seconds") + " * 1000", "Saved overlap · baseline"),
            (maximum("pipeline_observation_timestamp_seconds") + " * 1000", "Saved overlap · cutoff"),
            (f'max by(component) ({metric("pipeline_current_timestamp_seconds", HOUSE)}) * 1000', "{{component}} · native observation"),
        ], 0, 84, width=24, unit="dateTimeAsIso", description="Independent timestamps remain visible even when old. Reporter refresh never refreshes the saved overlap cutoff or native feeder/consumer observation times."),
        panel("text", "Pipeline measurement scope and ETA baseline", [], 0, 89, 24, 4,
              extra={"options": {"mode": "markdown", "content":
                  "**The existing ETA and phase-cost panels use eight earlier serial cycles.** The concurrent pipeline observation proves bounded overlap, not a newly calibrated finish time or an optimal worker setting.\n\n"
                  "**No double credit:** feeder adoptions and prior-buffer adoptions are split and already counted in library totals. Transfer/slot unions are nonadditive; slot lifetime is not pure CPU time. Current ready/active/state observations have their own freshness and can be unavailable while the saved observation remains visible.\n\n"
                  "The producer owns configuration and generation handoff. This read-only reporting does not launch workers, probe media, renew allowance or change resources."}}),
    ]
    for index in (3, 4):
        items[index]["fieldConfig"]["defaults"]["mappings"] = [{"type": "value", "options": {
            "0": {"text": "Unavailable", "color": "orange"}, "1": {"text": "Observed"},
        }}]
    return items
