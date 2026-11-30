"""Emit a promtool test document for the dashboard's actual fleet and occupancy expressions.

Run this file through `promtool test rules /dev/stdin`. The synthetic traces use
two remote outputs, one of which was already credited to the selected base.
"""
import json
from pathlib import Path


def query_fixtures():
    """Return cases with differing scope, verification and occupancy evidence."""
    path = Path(__file__).resolve().parents[2] / "gitops/clusters/homelab/apps/photo-enrichment/knowledge-index-dashboard.yaml"
    rows = json.loads(path.read_text().split("  knowledge-index.json: |")[1])["panels"]
    panels = {p["id"]: p for p in rows}
    geometry = 'job="proxmox-node-exporter",instance="pumped-piglet"'
    household = 'scope="household_library",stage="temporal_evidence"'
    base = {
        f'photo_geometry_sources{{{geometry},state="ready"}}': 8,
        f'photo_geometry_sources{{{geometry},state="pending"}}': 2,
        f'photo_geometry_remote_verified_outputs{{{geometry},backend="chief-horse/cpu",compatibility="accepted",profile="123456789"}}': 2,
        f'photo_geometry_fleet_unique_eligible_source_versions{{{geometry}}}': 9,
        f'photo_geometry_fleet_overlapping_source_versions{{{geometry}}}': 1,
        f'photo_geometry_remote_status_known{{{geometry}}}': 1,
        f'photo_geometry_compatibility_registry_known{{{geometry}}}': 1,
        f'photo_geometry_remote_verification_errors{{{geometry}}}': 0,
        f'photo_geometry_snapshot_timestamp_seconds{{{geometry}}}': 600,
        f'photo_geometry_inventory_timestamp_seconds{{{geometry}}}': 600,
        f'photo_geometry_scope_fresh{{{geometry}}}': 1,
        f'knowledge_index_video_exporter_timestamp_seconds{{{household}}}': 600,
        f'knowledge_index_video_worker_state{{{household},state="active_library_batch"}}': 1,
        f'knowledge_index_video_active_workers{{{household},backend="mac-cpu"}}': 3,
    }
    def test(name, overrides, fleet, workers):
        inputs = dict(base, **overrides)
        def check(panel, index, value):
            return {"expr": panels[panel]["targets"][index]["expr"], "eval_time":"10m",
                    "exp_samples":[{"labels":"{}", "value":value}]}
        values = (9, 1, 90) if fleet else (-1, -1, -1)
        checks = [check(panel_id, 0, value) for panel_id, value in zip((9141, 9142, 9143), values)]
        checks.extend((check(9150, 3, 1 if fleet else -1), check(9109, 2, workers)))
        return {"name":name, "interval":"1m",
                "input_series":[{"series":key,"values":f"{value}x10"} for key,value in inputs.items() if value is not None],
                "promql_expr_test":checks}
    active = f'knowledge_index_video_worker_state{{{household},state="active_library_batch"}}'
    closed = f'knowledge_index_video_worker_state{{{household},state="closed_library_batch"}}'
    worker = f'knowledge_index_video_active_workers{{{household},backend="mac-cpu"}}'
    fleet_cases = [
        test("one overlapping remote version is counted once", {}, True, 3),
        test("unverified fleet cannot fall back to base", {f'photo_geometry_remote_status_known{{{geometry}}}':None}, False, 3),
        test("stale fleet and expired occupancy are unknown", {f'photo_geometry_snapshot_timestamp_seconds{{{geometry}}}':450,
            f'knowledge_index_video_exporter_timestamp_seconds{{{household}}}':500}, False, -1),
        test("closed and reaped household workers are zero", {active:None,closed:1,worker:0}, True, 0),
        test("a stale-open or absent household receipt cannot become zero", {active:None,worker:0}, True, -1),
    ]
    # Typecheck every generated executive target in a real TSDB. The final
    # exclusion keeps this syntax test independent of an individual provider.
    executive = {
        "name": "all executive inventory and backend expressions compile",
        "promql_expr_test": [
            {"expr": f"({t['expr']}) unless on() vector(1)", "eval_time": "10m", "exp_samples": []}
            for i in (9120, 9121, 9130) for t in panels[i]["targets"]
        ],
    }
    return {"rule_files":[], "tests":[*fleet_cases, *closed_geometry_cases(panels, geometry),
                                     *caption_eligibility_cases(panels), executive]}


def caption_eligibility_cases(panels):
    """Read the exact caption row that Grafana presents, including unavailable native evidence."""
    actual = panels[9130]["targets"][0]["expr"]
    labels = 'job="index",instance="exporter",hostname="catalog"'
    for name, gaps, success, clock, displayed, eligible, state in [
        ("same total cannot prove it is the previously reviewed cohort", 667, 1, 1800, "667", "Unknown", "15"),
        ("new gaps need native classification", 668, 1, 1800, "668", "Unknown", "15"),
        ("no exact gaps proves exhaustion for these versions", 0, 1, 1800, "0", "0", "16"),
        ("missing source leaves live gaps and eligible count unknown", None, 1, 1800, "Unknown", "Unknown", "Unobserved"),
        ("failed source leaves live gaps and eligible count unknown", 0, 0, 1800, "Unknown", "Unknown", "Unobserved"),
        ("expired catalog leaves live gaps and eligible count unknown", 0, 1, 600, "Unknown", "Unknown", "8"),
    ]:
        wanted = 'vector(1)'
        for label, value in {
            "workload":"Combined library captions", "remaining":eligible, "state":state,
            "remaining_unit":f"dispatchable versions · raw gaps: {displayed}",
        }.items():
            wanted = f'label_replace({wanted}, "{label}", "{value}", "", "")'
        observations = {
            f'knowledge_index_caption_coverage{{{labels},coverage="neither"}}': gaps,
            f'knowledge_index_exporter_success{{{labels}}}': success,
            f'knowledge_index_last_run_timestamp_seconds{{{labels}}}': clock,
        }
        yield {
            "name":name, "interval":"1m",
            "input_series":[{"series":k,"values":f"{v}x30"} for k,v in observations.items() if v is not None],
            "promql_expr_test":[{
                "expr": f"count(({actual}) and on(workload,remaining,state,remaining_unit) ({wanted}))",
                "eval_time":"30m", "exp_samples":[{"labels":"{}", "value":1}],
            }],
        }


def closed_geometry_cases(panels, geometry):
    """Exercise the real dashboard query with an expired worker and fresh ledgers."""
    def metric(name, state=None):
        label = f',state="{state}"' if state is not None else ""
        return f'photo_geometry_{name}{{{geometry}{label}}}'

    # Two photos are ready in the selected base and one is ready in an accepted
    # remote profile. The base-only state for that third photo is "unknown".
    observed = {
        metric("sources", s): n for s, n in
        (("ready", 2), ("pending", 0), ("running", 0), ("failed", 0), ("unknown", 1))
    }
    observed.update({metric(k): v for k, v in {
        "fleet_unique_eligible_source_versions": 3,
        "remote_status_known": 1, "remote_verification_errors": 0,
        "compatibility_registry_known": 1, "queue_status_unknown": 0,
        "scope_fresh": 1, "snapshot_timestamp_seconds": 600,
        "inventory_timestamp_seconds": 600, "worker_heartbeat_timestamp_seconds": 450,
        "rate_window_seconds": 300, "cold_unique_sources_per_second": 1 / 60,
    }.items()})
    query = panels[9147]["targets"][0]["expr"]
    cases = (
        ("verified exhaustion keeps the measured nonzero five-minute tail", {}, 1),
        ("verified exhaustion and measured zero", {metric("cold_unique_sources_per_second"): 0}, 0),
        ("worker heartbeat absent after exhaustion", {metric("worker_heartbeat_timestamp_seconds"): None}, 1),
        ("missing or unreadable rate is unknown", {metric("cold_unique_sources_per_second"): None}, None),
        ("unknown measurement window", {metric("rate_window_seconds"): None}, None),
        ("missing backlog disposition", {metric("sources", "running"): None}, None),
        ("work still pending with a stale worker", {metric("sources","pending"): 1}, None),
        ("a fleet coverage gap with an expired worker", {metric("fleet_unique_eligible_source_versions"): 2}, None),
        ("stale reporter", {metric("snapshot_timestamp_seconds"): 470}, None),
        ("unknown authority", {metric("scope_fresh"): 0}, None),
        ("unverifiable fleet coverage", {metric("remote_verification_errors"): 1}, None),
        ("known working base before remote fleet is measured",
         {metric("worker_heartbeat_timestamp_seconds"): 595, metric("remote_status_known"): None}, 1),
        ("unreadable queue ledger despite fresh heartbeat",
         {metric("worker_heartbeat_timestamp_seconds"): 595, metric("queue_status_unknown"): 1}, None),
    )
    for name, changes, expected in cases:
        inputs = observed | changes
        checks = [{"expr": query, "eval_time": "10m",
                   "exp_samples": [] if expected is None else [{"labels": "{}", "value": expected}]}]
        if metric("scope_fresh") in changes or metric("sources", "running") in changes:
            checks.append({"expr": panels[9105]["targets"][0]["expr"], "eval_time": "10m",
                           "exp_samples": [{"labels": "{}", "value": -1}]})
        yield {
            "name": name, "interval": "1m",
            "input_series": [{"series": key, "values": f"{value}x10"} for key, value in inputs.items() if value is not None],
            "promql_expr_test": checks,
        }
    trace = {
        metric("cold_unique_sources_per_second"): "0x9 0.1 0 stale",
        metric("snapshot_timestamp_seconds"): "0+60x12",
        metric("inventory_timestamp_seconds"): "0+60x12",
        metric("worker_heartbeat_timestamp_seconds"): "0x12",
    }
    op = panels[9130]["targets"][0]["expr"]
    geometry_row = 'vector(1)'
    for key, val in {"workload":"Photo body joints", "state":"14", "remaining":"0", "occupancy":"Unknown", "rate":"0"}.items():
        geometry_row = f'label_replace({geometry_row}, "{key}", "{val}", "", "")'
    def executive(panel, prefix, expected, at="11m"):
        target = next(t for t in panels[panel]["targets"] if t["legendFormat"].startswith(prefix))
        return {"expr": target["expr"], "eval_time": at, "exp_samples": [{"labels": "{}", "value": expected}]}
    video_scope = 'scope="household_library",stage="temporal_evidence"'
    eta = f'knowledge_index_video_conditional_seconds_remaining{{{video_scope},stratum="whole_library",basis="stratum_weighted",objective="terminal_disposition"}}'
    trace[eta] = "179640x12"
    trace[f'knowledge_index_video_exporter_timestamp_seconds{{{video_scope}}}'] = "0+60x11 0"
    yield {
        "name": "drained worker's observed tail expires, then the publisher loses its rate",
        "interval": "1m", "input_series": [
            {"series": k, "values": trace.get(k, f"{v}x12")} for k, v in (observed | trace).items()
        ],
        "promql_expr_test": [
            {"expr": query, "eval_time": at, "exp_samples": [] if value is None else [{"labels": "{}", "value": value}]}
            for at, value in (("10m", 6), ("11m", 0), ("12m", None))
        ] + [
            {"expr": f"count(({op}) and on(workload,state,remaining,occupancy,rate) ({geometry_row}))",
             "eval_time": "11m", "exp_samples":[{"labels":"{}", "value":1}]},
            executive(9104, "Photo joints", 0), executive(9105, "Photo joints", 0),
            executive(9105, "Video", 179640), executive(9105, "Video", -1, "12m"),
        ],
    }


if __name__ == "__main__":
    print(json.dumps(query_fixtures()))
