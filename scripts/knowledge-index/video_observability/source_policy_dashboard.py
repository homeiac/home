"""Display native current policy separately from historical first activation."""

from typing import Any, Callable

from .dashboard import HOUSE, metric


def build(detail: Callable[..., dict[str, Any]], panel: Callable[..., dict[str, Any]]) -> list[dict[str, Any]]:
    """Append only detail panels; all original overview IDs/geometry survive."""
    def maximum(name: str, labels: str = "") -> str:
        return f'max({metric(name, HOUSE + labels)})'

    def exported(expression: str) -> str:
        return f'({expression}) and on() ({maximum("exporter_timestamp_seconds")} > time() - 90)'

    native_clock = maximum("source_policy_observed_timestamp_seconds")

    def current(expression: str) -> str:
        return exported(f'({expression}) and on() ({native_clock} > time() - 30)')

    fresh_status = f'max by(reason) ({metric("source_policy_observation_available", HOUSE + ",reason=\"fresh\"")})'
    other_status = f'max by(reason) ({metric("source_policy_observation_available", HOUSE + ",reason!=\"fresh\"")})'
    status = (f'(({fresh_status}) and on() ({native_clock} > time() - 30)) or ({other_status}) or '
              f'label_replace((({fresh_status}) * 0) and on() ({native_clock} <= time() - 30), "reason", "stale_at_query", "", "")')

    def amount(window: str, kind: str) -> str:
        return current(maximum("source_policy_bytes", f',window="{window}",kind="{kind}"'))

    items = [
        detail("Current source · activation and effective allowance", [
            (amount("activation", "limit"), "Initial activation limit"),
            (amount("activation", "remaining"), "Initial activation remaining"),
            (amount("effective", "available"), "Native effective byte allowance"),
            (amount("owner_gated", "available"), "After owner switch / STOP"),
        ], 0, 93, width=8, unit="bytes", description="Native standing_source budget_snapshot, using exactly the admission calculation. During activation, effective allowance may be smaller than rolling allowance. Activation remaining is not applicable after that phase and is omitted, not zero. Owner-gated bytes do not prove complete admission, peer health or computational progress."),
        detail("Current source · trailing-window budget", [
            (amount("rolling", "limit"), "Rolling limit"),
            (amount("rolling", "charged"), "Settled bytes in trailing window"),
            (amount("rolling", "reserved"), "In-flight reservations"),
            (amount("rolling", "available"), "Native rolling bytes available"),
        ], 8, 93, width=8, unit="bytes", description="Current native trailing-window arithmetic, not lifetime charges or an old generation's cap. Reservations remain included. Values require a valid native observation within30 seconds and an exporter report within90 seconds."),
        detail("Current source · lifetime accounting", [
            (amount("lifetime", "charged"), "Lifetime settled charges"),
            (amount("lifetime", "reserved"), "Lifetime in-flight reservations"),
            (amount("lifetime", "inherited_undated"), "Inherited undated charges"),
        ], 16, 93, width=8, unit="bytes", description="Cumulative accounting can exceed the old first-activation cap or the current rolling cap. That alone is not an over-budget condition and cannot disable totals/ETA reporting. Native validated ledger history is retained; no counter reset or admission override occurs."),
        detail("Current source · configured reader ceilings", [
            (current(maximum("source_policy_configured_rate_bytes_per_second", ',kind="normal"')), "Configured normal ceiling"),
            (current(maximum("source_policy_configured_rate_bytes_per_second", ',kind="pressure"')), "Configured pressure ceiling"),
            (current(maximum("source_policy_extent_bytes")), "Configured extent cap"),
            (current(maximum("source_policy_pressure_threshold_percent")), "Configured IO-full threshold"),
            (current(maximum("source_policy_selected_rate_available")), "Selected instantaneous rate"),
        ], 0, 98, width=12, unit="Bps", description="Configured limits, not observed transfer speed or a live selected rate. Selected instantaneous rate is unavailable without an actual on-host observation. Optional extent/threshold fields remain unavailable on qualified older helper versions; never substitute zero."),
        detail("Current source · owner switch and STOP", [
            (current(f'max by(phase,owner_state) ({metric("source_policy_state", HOUSE)})'), "{{phase}} · owner {{owner_state}}"),
            (current(maximum("source_policy_operator_stop")), "Source owner STOP flag"),
        ], 12, 98, width=12, description="Configured source policy phase and actual owner switch/STOP observation. Active does not imply useful model work or a health pass. A profile-change stop is distinct from a failure; reporting never changes these controls."),
        detail("Source policy · availability and missing detail", [
            (exported(status), "Standing policy · {{reason}}"),
            (exported(f'max by(reason) ({metric("constraint_observation_available", HOUSE)})'), "Historical first activation · {{reason}}"),
            (current(f'min({metric("source_policy_detail_available", HOUSE)})'), "Optional activation / extent / PSI detail"),
        ], 0, 103, width=24, description="A malformed/missing/stale current policy is constraint_unavailable; a bad legacy reference cannot stop authoritative queue/ETA exports. Optional additive fields missing from the installed qualified helper are explicitly unavailable. Neither exporter heartbeat nor an old legacy horizon supplies current policy evidence."),
        detail("Current source · native policy observation and windows", [
            (maximum("source_policy_observed_timestamp_seconds") + " * 1000", "Native budget observation"),
            (f'max by(kind) ({metric("source_policy_timestamp_seconds", HOUSE)}) * 1000', "{{kind}}"),
        ], 0, 108, width=24, unit="dateTimeAsIso", description="Actual native collection time and activation/trailing-window boundaries. Old observation time remains visible when its current budget series expire; report refresh does not refresh native data. Execution slices are not a new byte grant."),
        panel("text", "Source-policy interpretation", [], 0, 113, 24, 4,
              extra={"options": {"mode": "markdown", "content":
                  "**Current standing policy and historical first activation are separate.** Lifetime charges exceeding a legacy cap do not invalidate queue totals, the serial-reference ETA or a valid current rolling policy. Missing/invalid policy affects only policy telemetry.\n\n"
                  "The reporter discovers the installed source LaunchAgent's release/config and invokes only its bounded, read-only `standing_source --budget-status` API with bytecode writes disabled. No worker service, policy, ledger, STOP file or quota is changed. Configured normal/pressure ceilings are not the selected instantaneous rate or measured throughput."}}),
    ]
    items[3]["fieldConfig"]["overrides"].extend([
        {"matcher": {"id": "byName", "options": "Configured extent cap"}, "properties": [{"id": "unit", "value": "bytes"}]},
        {"matcher": {"id": "byName", "options": "Configured IO-full threshold"}, "properties": [{"id": "unit", "value": "percent"}]},
        {"matcher": {"id": "byName", "options": "Selected instantaneous rate"}, "properties": [{"id": "mappings", "value": [{"type": "value", "options": {"0": {"text": "Unavailable", "color": "orange"}}}]}]},
    ])
    items[4]["fieldConfig"]["defaults"]["mappings"] = [{"type": "value", "options": {"1": {"text": "Observed"}}}]
    items[4]["fieldConfig"]["overrides"].append({"matcher": {"id": "byName", "options": "Source owner STOP flag"}, "properties": [{"id": "mappings", "value": [{"type": "value", "options": {"0": {"text": "Not set"}, "1": {"text": "Set · source disabled", "color": "orange"}}}]}]})
    items[5]["fieldConfig"]["defaults"]["mappings"] = [{"type": "value", "options": {"0": {"text": "Unavailable", "color": "orange"}, "1": {"text": "Observed"}}}]
    return items
