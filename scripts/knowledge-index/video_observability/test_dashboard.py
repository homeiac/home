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
    title = "Video processing · Cricket and household temporal evidence"
    assert sum(p["title"] == title for p in panels) == 1
    start = next(index for index, panel in enumerate(panels) if panel["title"] == title)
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
    assert all(p["gridPos"]["y"] == row_y + 7 and p["gridPos"]["w"] == 12 for p in panels[7:9])
    content = panels[9]["options"]["content"]
    assert all(unit in content for unit in ("household", "five-Cricket-video", "partitions", "not completed joints"))
    assert "No reviewed four/six/wicket or canonical-publication completion is claimed" in content
    assert all("closed batch average" not in t["legendFormat"] or "diagnostic_wall_seconds" in t["expr"] for t in panels[7]["targets"])
    # No absent-series fallback can turn unobserved work into a measured zero.
    assert not any("or vector(0)" in t["expr"] for p in panels[:15] for t in p.get("targets", []))
