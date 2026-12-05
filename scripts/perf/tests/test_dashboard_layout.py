"""Reject attractive but structurally wrong alternatives to the user's layout."""
from copy import deepcopy
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from dashboard_layout import check_layout


def layout():
    titles = ["Time to drain queue", "Items complete or reused", "Items queued or running", "Stage completion",
              "Failed or withheld", "Last progress report",
              "Results saved per minute by backend (15 min)", "Results saved by backend"]
    panels = [{"id": 1, "type": "row", "title": "Workload", "gridPos": {"y": 0, "h": 1}}]
    for i, title in enumerate(titles):
        panels.append({"id": i + 2, "title": title, "type": "stat" if i < 6 else "timeseries",
                       "gridPos": {"x": i * 4 if i < 6 else (i - 6) * 12,
                                   "y": 1 if i < 6 else 7, "w": 4 if i < 6 else 12,
                                   "h": 6 if i < 6 else 10}})
    return {"panels": panels}


def test_expected_and_served_nested_layouts():
    document = layout()
    assert len(check_layout(document, "Workload")["panel_ids"]) == 8
    nested = deepcopy(document)
    nested["panels"][0]["panels"] = nested["panels"][1:]
    nested["panels"] = nested["panels"][:1]
    assert check_layout({"dashboard": nested}, "Workload")["status"] == "pass"


def test_eta_cannot_be_hidden_after_progress_cards():
    document = layout()
    titles = [p['title'] for p in document['panels'][1:7]]
    titles = titles[1:5] + titles[:1] + titles[5:]
    for panel, title in zip(document['panels'][1:7], titles):
        panel['title'] = title
    with pytest.raises(ValueError, match='layout:'):
        check_layout(document, 'Workload')


@pytest.mark.parametrize("field,value", [("x", 1), ("w", 8), ("y", 2), ("h", 5), ("x", True)])
def test_misaligned_or_unequal_cards_fail(field, value):
    document = layout()
    document["panels"][2]["gridPos"][field] = value
    with pytest.raises(ValueError, match="layout:"):
        check_layout(document, "Workload")


@pytest.mark.parametrize("mutation", ["mini", "order", "chart_type", "gap", "id", "row"])
def test_substitute_layouts_fail(mutation):
    document = layout()
    if mutation == "mini":
        document["panels"] = document["panels"][:5]
    elif mutation == "order":
        document["panels"][1], document["panels"][2] = document["panels"][2], document["panels"][1]
    elif mutation == "chart_type":
        document["panels"][7]["type"] = "stat"
    elif mutation == "gap":
        document["panels"][7]["gridPos"]["y"] += 1
    elif mutation == "id":
        document["panels"][2]["id"] = 2
    else:
        document["panels"].append(deepcopy(document["panels"][0]))
    with pytest.raises(ValueError, match="layout:"):
        check_layout(document, "Workload")


def test_extra_panel_cannot_cover_valid_overview():
    document = layout()
    extra = deepcopy(document["panels"][1])
    extra["id"] = 99
    document["panels"].append(extra)
    with pytest.raises(ValueError, match="overlaps"):
        check_layout(document, "Workload")
    extra["gridPos"]["y"] = 17
    assert check_layout(document, "Workload")["status"] == "pass"


def test_missing_row_and_malformed_extra_fail():
    with pytest.raises(ValueError, match="named workload row"):
        check_layout(layout(), "Absent")
    document = layout()
    extra = deepcopy(document["panels"][1])
    extra.update(id=99)
    extra["gridPos"]["y"] = "17"
    document["panels"].append(extra)
    with pytest.raises(ValueError, match="integer grid"):
        check_layout(document, "Workload")


def test_next_workload_row_is_not_absorbed():
    document = layout()
    document["panels"].append({"id": 100, "type": "row", "title": "Other",
                                "gridPos": {"y": 17, "h": 1}})
    assert len(check_layout(document, "Workload")["panel_ids"]) == 8
