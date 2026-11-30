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
    return {"rule_files":[], "tests":[
        test("one overlapping remote version is counted once", {}, True, 3),
        test("unverified fleet cannot fall back to base", {f'photo_geometry_remote_status_known{{{geometry}}}':None}, False, 3),
        test("stale fleet and expired occupancy are unknown", {f'photo_geometry_snapshot_timestamp_seconds{{{geometry}}}':450,
            f'knowledge_index_video_exporter_timestamp_seconds{{{household}}}':500}, False, -1),
        test("closed and reaped household workers are zero", {active:None,closed:1,worker:0}, True, 0),
        test("a stale-open or absent household receipt cannot become zero", {active:None,worker:0}, True, -1),
    ]}


if __name__ == "__main__":
    print(json.dumps(query_fixtures()))
