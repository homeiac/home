"""Capture private read-only queue windows for group-action tuning."""

import argparse
import json
import os
import sqlite3
import time
from contextlib import closing
from pathlib import Path

DEFAULT_ROOT = (
    Path.home()
    / "Library/Application Support/photo-memory-acceptance/library-enrichment"
)


def read_db(path):
    return sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=5)


def save(path, value):
    with path.open("x") as handle:
        json.dump(value, handle, sort_keys=True)


def snapshot(root, output, first, since=None):
    # The queue is mutable. Save each observed terminal/retry disposition before a
    # later scheduler pass can replace its timestamp or retry a deferred input.
    with closing(read_db(root / "group-queue.sqlite3")) as group:
        group.execute("BEGIN")
        counts = dict(group.execute("SELECT status,count(*) FROM jobs GROUP BY status"))
        moment = time.time_ns()
        recent = []
        if since is not None:
            recent = group.execute(
                """SELECT asset,version,status,outcome,updated,attempts,priority
                FROM jobs WHERE updated>=? AND updated<=? AND status NOT IN ('pending','running')""",
                (since / 1e9 - 1, moment / 1e9),
            ).fetchall()
        if first:
            jobs = dict(
                group.execute(
                    "SELECT asset,version FROM jobs WHERE status IN ('pending','running')"
                )
            )
            save(output / "scope.json", {"observed_ns": moment, "jobs": jobs})
        running = dict(
            group.execute("""SELECT json_extract(outcome,'$.backend'), count(*)
            FROM jobs WHERE status='running' GROUP BY 1""")
        )
    with closing(read_db(root / "library.sqlite3")) as db:
        primary = dict(db.execute("SELECT status,count(*) FROM jobs GROUP BY status"))
    participant = json.loads((root / "participant-progress.json").read_text())
    return {
        "observed_ns": moment,
        "states": counts,
        "running": running,
        "primary": primary,
        "participant": participant,
        "recent": recent,
    }


def capture(root, output, duration, interval):
    os.umask(0o077)
    output.mkdir(parents=True, exist_ok=False)
    previous = None
    end = None
    tick = time.monotonic()
    with (output / "samples.jsonl").open("x") as samples:
        while True:
            closing_tick = end is not None and time.monotonic() >= end
            sample = snapshot(root, output, samples.tell() == 0, previous)
            previous = sample["observed_ns"]
            if end is None:
                end = time.monotonic() + duration
            samples.write(json.dumps(sample, sort_keys=True) + "\n")
            samples.flush()
            if closing_tick:
                break
            tick += interval
            time.sleep(max(0.0, min(tick, end) - time.monotonic()))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("output", type=Path)
    p.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    p.add_argument("--duration", type=int, default=300)
    p.add_argument("--interval", type=int, default=10)
    a = p.parse_args()
    if min(a.duration, a.interval) <= 0:
        p.error("capture duration and interval must be positive")
    capture(a.root, a.output, a.duration, a.interval)
