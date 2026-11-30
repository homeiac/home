"""Publish aggregate face-category repair counts from committed enrichment receipts."""

import json
import math
from pathlib import Path

FIELDS = (
    "scanned_faces", "changed_categories", "categories_withheld", "categories_added",
    "categories_reclassified", "flagged_conflicts", "derived", "evidence_unknown",
    "visual_only", "unchanged_categories",
)
METRIC = "knowledge_index_photo_age_tag_faces"


def render(root: Path) -> str:
    """Keep first-pass deltas and latest outcomes independent on every scrape."""
    lines = [
        f"# HELP {METRIC} Face counts from the first committed backfill or latest completed refresh.",
        f"# TYPE {METRIC} gauge",
        "# TYPE knowledge_index_photo_age_tag_receipt_valid gauge",
        "# TYPE knowledge_index_photo_age_tag_elapsed_seconds gauge",
    ]
    for scope, filename, stage in (
        ("backfill", "age-tag-backfill.json", "library-age-tag-backfill"),
        ("latest", "age-tag-progress.json", "library-age-tag-refresh"),
    ):
        path = root / filename
        if not path.exists():
            continue
        try:
            data = json.loads(path.read_text())
            if any(type(data[k]) is not int or data[k] < 0 for k in FIELDS):
                raise ValueError("Invalid count")
            if any(type(data[k]) not in (float, int) or not math.isfinite(data[k]) or data[k] < 0
                   for k in ("elapsed_seconds", "observed")):
                raise ValueError("Invalid timestamp or elapsed time")
            if data["changed_categories"] != sum(data[k] for k in (
                "categories_reclassified", "categories_withheld", "categories_added"
            )):
                raise ValueError("Inconsistent category changes")
        except (OSError, ValueError, TypeError, KeyError):
            lines.append(f'knowledge_index_photo_age_tag_receipt_valid{{scope="{scope}"}} 0')
            continue
        lines.append(f'knowledge_index_photo_age_tag_receipt_valid{{scope="{scope}"}} 1')
        for field in FIELDS:
            lines.append(f'{METRIC}{{scope="{scope}",measure="{field}"}} {data[field]}')
        lines.append(f'knowledge_index_photo_age_tag_elapsed_seconds{{scope="{scope}"}} {data["elapsed_seconds"]}')
        # Standard photo-stage panels distinguish effective-category changes from retained categories.
        for state, field in (("complete", "changed_categories"), ("reused", "unchanged_categories")):
            lines.append(f'knowledge_index_photo_stage_items{{stage="{stage}",state="{state}"}} {data[field]}')
        lines.append(f'knowledge_index_photo_stage_updated_timestamp_seconds{{stage="{stage}"}} {data["observed"]}')
    return "\n".join(lines) + "\n"
