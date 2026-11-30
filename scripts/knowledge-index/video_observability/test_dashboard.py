"""The requested overview layout and honest mixed-stage reporting contract."""
import runpy
from pathlib import Path


def test_video_overview_layout_preserves_existing_bookmarks() -> None:
    generator = Path(__file__).parents[1] / "gen-dashboard.py"
    namespace = runpy.run_path(str(generator))
    dashboard = namespace["dashboard"]()
    panels = dashboard["panels"]
    assert len({p["id"] for p in panels}) == len(panels)
    old = {p["id"] for p in panels if p["id"] <= 300}
    assert old == set(range(1, 301))
    title = "Video processing · household library temporal evidence"
    assert sum(p["title"] == title for p in panels) == 1
    assert sum(p["id"] == 301 and p["type"] == "row" for p in panels) == 1
    start = next(index for index, panel in enumerate(panels) if panel["title"] == title)
    reference = [next(p for p in panels if p["id"] == panel_id) for panel_id in (248,249,250,251,252,253,273,274)]
    panels = panels[start:]
    row_y = panels[0]["gridPos"]["y"]
    cards = panels[1:7]
    assert [p["title"] for p in cards] == [
        "Items complete or reused", "Items queued, running or blocked", "Stage completion",
        "Failed or withheld", "Time to drain queue", "Last durable progress",
    ]
    assert [p["gridPos"]["x"] for p in cards] == [0, 4, 8, 12, 16, 20]
    assert all(p["gridPos"]["w"] == 4 and p["gridPos"]["y"] == row_y + 1 for p in cards)
    assert all(p["fieldConfig"]["defaults"]["noValue"].startswith("Unavailable") for p in cards)
    assert [p["title"] for p in panels[7:9]] == [
        "Results saved per minute by backend", "Results saved by backend"]
    assert [p["gridPos"]["x"] for p in panels[7:9]] == [0, 12]
    assert all(p["gridPos"]["y"] == row_y + 5 and p["gridPos"]["w"] == 12 for p in panels[7:9])
    for actual, original in zip(panels[1:9], reference):
        assert actual["gridPos"]["h"] == original["gridPos"]["h"]
        assert actual["options"] == original["options"]
    assert panels[9]["gridPos"]["y"] == row_y + 12
    assert panels[5]["fieldConfig"]["defaults"]["decimals"] == 1
    content = panels[9]["options"]["content"]
    assert all(unit in content for unit in ("household", "five-Cricket-video", "partitions", "not completed joints"))
    assert "No reviewed four/six/wicket or canonical-publication completion is claimed" in content
    assert all("closed batch average" not in t["legendFormat"] or "diagnostic_wall_seconds" in t["expr"] for t in panels[7]["targets"])
    # No absent-series fallback can turn unobserved work into a measured zero.
    assert not any("or vector(0)" in t["expr"] for p in panels[:15] for t in p.get("targets", []))


def test_conditional_projection_keeps_scope_clock_and_freshness_explicit() -> None:
    """Prevent unit or scope mistakes that turn a scenario into a fleet ETA."""
    namespace = runpy.run_path(str(Path(__file__).parents[1] / "gen-dashboard.py"))
    generated = namespace["dashboard"]()["panels"]
    panels = {p["title"]: p for p in generated}
    # Other workload sections use this same title; select by preserved video ID.
    eta = next(p for p in generated if p["id"] == 306)
    assert eta["fieldConfig"]["defaults"]["unit"] == "s"
    expression = eta["targets"][0]["expr"]
    assert 'stratum="short_bounded"' in expression
    assert 'objective="terminal_disposition"' in expression
    assert all(text in expression for text in ("Whole library", "active_cycles", "elapsed_window", "time() - 90"))
    for title in ("Timing evidence · window and remainder age", "First activation · historical time bounds"):
        dated = panels[title]
        assert dated["fieldConfig"]["defaults"]["unit"] == "dateTimeAsIso"
        assert all(" * 1000" in target["expr"] for target in dated["targets"])
    strata = panels["Remaining videos · measured-route eligibility"]
    assert 'max by(stratum)' in strata["targets"][0]["expr"]
    assert "time() - 90" in strata["targets"][0]["expr"]
    text = panels["Video projection · assumptions and next action"]["options"]["content"]
    assert "Whole-library estimate is a provisional scenario" in text
    assert "Administrative idle" in text


def test_pipeline_and_policy_expire_on_native_clocks_before_exporter_expiry() -> None:
    """A fresh-ish exporter must not keep older ready/budget observations current."""
    namespace = runpy.run_path(str(Path(__file__).parents[1] / "gen-dashboard.py"))
    panels = {p["id"]: p for p in namespace["dashboard"]()["panels"]}
    for ident in (333, 335, 338, 339, 340, 341, 342):
        for target in panels[ident]["targets"]:
            assert 'time() - 30' in target['expr']
            assert 'time() - 90' in target['expr']
    for ident in (334, 343):
        assert 'stale_at_query' in panels[ident]['targets'][0]['expr']
        assert 'timestamp_seconds' in panels[ident]['targets'][0]['expr']
    assert 'pipeline_current_cpu_observation_available' in str(panels[334]['targets'])
    assert panels[311]['title'].startswith('Cached trial')
