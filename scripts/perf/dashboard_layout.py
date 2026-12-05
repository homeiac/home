"""Check the requested six-card/two-chart Grafana layout without contacting Grafana."""

import re


CARDS = (
    r"(?:.*ETA.*|Time to (?:drain queue|finish))",
    r"Items complete or reus.*",
    r"Items queued.*running.*",
    r"Stage completion",
    r"Failed or withheld",
    r"Last (?:durable )?progress(?: report)?",
)
CHARTS = (r"Results saved per minute by backend.*", r"Results saved by backend")
BACKFILL_CARDS = (CARDS[0], r"Videos in scope", r"Whole videos refreshed",
                  r"Skipped · no location", r"Videos remaining", r"Needs review")

FACE_BACKFILL_CARDS = (CARDS[0], r"Videos in inventory", r"Videos with retained frames",
                       r"Frames verified", r"Frames remaining", r"Frames held")

def check_layout(document: dict, row_title: str) -> dict:
    """Require a named workload's full layout, allowing expanded or nested rows.

    This checks structure only. Query/native accuracy, freshness and actual rendered
    readability remain independent checks. Titles cannot substitute for geometry.
    """
    dashboard = document.get("dashboard", document)
    panels = dashboard["panels"]
    matches = [i for i, p in enumerate(panels)
               if p.get("type") == "row" and p.get("title") == row_title]
    if len(matches) != 1:
        raise ValueError("layout: require exactly one named workload row")
    index = matches[0]
    row = panels[index]
    if row.get("panels"):
        section = row["panels"]
    else:
        section = []
        for panel in panels[index + 1:]:
            if panel.get("type") == "row":
                break
            section.append(panel)
    if len(section) < 8:
        raise ValueError("layout: six summary cards and two backend charts required")
    y = row["gridPos"]["y"] + row["gridPos"]["h"]
    ids = [p["id"] for p in section]
    if len(ids) != len(set(ids)):
        raise ValueError("layout: duplicate panel IDs")
    checked = []
    cards = next((patterns for patterns in (CARDS, BACKFILL_CARDS, FACE_BACKFILL_CARDS)
                  if all(re.fullmatch(pattern, panel.get('title',''))
                         for panel, pattern in zip(section[:6], patterns))), CARDS)
    for group, patterns, kind, width in (
        (section[:6], cards, "stat", 4),
        (section[6:8], CHARTS, "timeseries", 12),
    ):
        heights = set()
        for i, (panel, pattern) in enumerate(zip(group, patterns)):
            grid = panel["gridPos"]
            if panel.get("type") != kind or not re.fullmatch(pattern, panel.get("title", "")):
                raise ValueError("layout: wrong panel order, title or type")
            if any(type(grid.get(k)) is not int for k in ("x", "y", "w", "h")):
                raise ValueError("layout: integer grid coordinates required")
            if grid["x"] != i * width or grid["w"] != width or grid["y"] != y or grid["h"] <= 0:
                raise ValueError("layout: panels must fill one aligned row at equal widths")
            heights.add(grid["h"])
            checked.append(panel["id"])
        if len(heights) != 1:
            raise ValueError("layout: unequal panel heights")
        y += heights.pop()
    # Extra diagnostics may follow, but must not obscure the validated overview.
    for panel in section[8:]:
        grid = panel["gridPos"]
        if any(type(grid.get(k)) is not int for k in ("x", "y", "w", "h")):
            raise ValueError("layout: integer grid coordinates required")
        if grid["y"] < y or grid["h"] <= 0 or grid["w"] <= 0 or not 0 <= grid["x"] < 24 or grid["x"] + grid["w"] > 24:
            raise ValueError("layout: extra panel overlaps overview or leaves grid")
    return {"check": "dashboard_layout", "status": "pass", "row": row_title,
            "panel_ids": checked, "scope": "structure_only_not_render_or_metric_validation"}
