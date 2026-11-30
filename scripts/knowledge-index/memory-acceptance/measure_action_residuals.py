"""Report outstanding action-inference batches from the live planner without dispatch."""
import argparse
from collections import Counter
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import time

from action_evidence import plan_for_asset


def measure(root: Path) -> dict:
    """Freeze pending jobs, evaluate missing slots, and report successful prior-hour calls."""
    cutoff = time.time()
    with closing(sqlite3.connect((root / "group-queue.sqlite3").as_uri() + "?mode=ro", uri=True)) as queue:
        queue.execute("BEGIN")
        jobs = queue.execute(
            "SELECT asset,version FROM jobs WHERE status='pending' ORDER BY asset"
        ).fetchall()
        rates = queue.execute(
            """SELECT json_extract(outcome,'$.backend') AS backend, count(*),
               sum(json_array_length(outcome,'$.timing.model_request_seconds'))
               FROM jobs WHERE status='complete' AND updated>=? AND updated<?
               AND backend IN ('mac-metal','rtx3070') GROUP BY backend""",
            (cutoff - 3600, cutoff),
        ).fetchall()
    totals = Counter()
    with closing(sqlite3.connect((root / "library.sqlite3").as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("ATTACH DATABASE ? AS source", ((root / "reader-identity.sqlite3").as_uri() + "?mode=ro",))
        db.execute("BEGIN")
        for asset, version in jobs:
            plan = plan_for_asset(root, asset, db=db)
            if not plan or plan["input_hash"] != version:
                totals["stale_or_ineligible"] += 1
                continue
            missing = len(plan["missing"])
            totals["all_actor_batches"] += 2 * ((len(plan["claims"]) + 3) // 4)
            totals["unresolved_actor_batches"] += 2 * ((missing + 3) // 4)
            totals["unresolved_face_slots"] += missing
            if missing:
                totals["photos_requiring_fallback"] += 1
            elif plan["withheld"]:
                totals["photos_with_withholds"] += 1
            elif all(plan["claims"].values()):
                totals["photos_resolved_from_saved_evidence"] += 1
    return {
        "pending_snapshot": len(jobs),
        "cutoff_unix": cutoff,
        "counts": dict(totals),
        "preceding_hour_complete_jobs": {
            backend: {"photos": count, "recorded_model_calls": calls} for backend, count, calls in rates
        },
        "elapsed_seconds": time.time() - cutoff,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    print(json.dumps(measure(parser.parse_args().root.resolve()), indent=2))
