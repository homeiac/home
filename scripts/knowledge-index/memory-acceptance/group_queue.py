"""Dispatch whole-photo work within the existing photo allocation. SQLite is scheduling state."""

import argparse
import fcntl
import json
import os
import sqlite3
import subprocess
import sys
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from itertools import groupby
from pathlib import Path

from group_activity import PROFILE, source_key
from group_activity_worker import eligible, process

STAGE = "library-group-actions"
DATABASE = "group-queue.sqlite3"
MAC = "http://127.0.0.1:19476"


def connect(root):
    return sqlite3.connect(root / DATABASE, timeout=30)


def reconcile(root):
    """Register a consistent identity snapshot. Invalidate jobs on pixels or face changes."""
    with (
        closing(
            sqlite3.connect((root / "library.sqlite3").as_uri() + "?mode=ro", uri=True)
        ) as src,
        closing(connect(root)) as db,
    ):
        src.execute(
            "ATTACH DATABASE ? AS ident",
            ((root / "reader-identity.sqlite3").as_uri() + "?mode=ro",),
        )
        src.execute("BEGIN")
        owner, library, observed = src.execute(
            "SELECT owner,library,observed FROM ident.metadata"
        ).fetchone()
        if (
            src.execute("SELECT owner,library FROM scope").fetchone()
            != (owner, library)
            or not 0 <= time.time() - observed < 900
        ):
            raise ValueError("Identity inventory requires refresh")
        db.execute("PRAGMA journal_mode=WAL")
        db.executescript("""CREATE TABLE IF NOT EXISTS jobs(asset TEXT PRIMARY KEY, version TEXT NOT NULL,
            priority INTEGER NOT NULL, status TEXT NOT NULL, attempts INTEGER DEFAULT 0, outcome TEXT, updated REAL);
            CREATE INDEX IF NOT EXISTS runnable ON jobs(status,priority,asset);
            CREATE TEMP TABLE inventory(asset TEXT PRIMARY KEY);""")
        rows = src.execute("""SELECT p.id,p.checksum,f.face,f.box,r.card FROM photos p
            JOIN ident.photos i ON i.asset=p.id AND i.checksum=p.checksum JOIN ident.faces f ON f.photo=p.id
            LEFT JOIN reviewed r ON r.photo=p.id ORDER BY p.id""")
        with db:
            # Caller owns the same exclusive writer lock used by the single-photo tool.
            db.execute("UPDATE jobs SET status='pending' WHERE status='running'")
            for asset, faces in groupby(rows, key=lambda row: row[0]):
                group = list(faces)
                if not eligible(json.loads(group[0][4] or "{}")):
                    continue
                key = source_key(
                    asset, group[0][1], {row[2]: json.loads(row[3]) for row in group}
                )
                db.execute("INSERT INTO inventory VALUES(?)", (asset,))
                db.execute(
                    """INSERT INTO jobs(asset,version,priority,status) VALUES(?,?,?,'pending')
                       ON CONFLICT(asset) DO UPDATE SET version=excluded.version,priority=excluded.priority,
                       status='pending',attempts=0,outcome=NULL,updated=NULL WHERE jobs.version != excluded.version""",
                    (asset, key, int(len(group) == 1)),
                )
            db.execute(
                "DELETE FROM jobs WHERE asset NOT IN (SELECT asset FROM inventory)"
            )
            stored = {p.stem for p in (root / "reader-group-activity").glob("*.json")}
            missing = [
                (asset,)
                for (asset,) in db.execute(
                    "SELECT asset FROM jobs WHERE status IN ('complete','reused','withheld')"
                )
                if asset not in stored
            ]
            db.executemany(
                "UPDATE jobs SET status='pending',attempts=0,outcome=NULL WHERE asset=?",
                missing,
            )


def take(db, backend):
    with db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute(
            "SELECT asset,version,attempts FROM jobs WHERE status='pending' ORDER BY priority,asset LIMIT 1"
        ).fetchone()
        if row:
            db.execute(
                "UPDATE jobs SET status='running',outcome=?,updated=? WHERE asset=?",
                (json.dumps({"backend": backend}), time.time(), row[0]),
            )
        return row


def primary_busy(root):
    with closing(
        sqlite3.connect((root / "library.sqlite3").as_uri() + "?mode=ro", uri=True)
    ) as db:
        return (
            db.execute(
                "SELECT 1 FROM jobs WHERE status IN ('pending','running') LIMIT 1"
            ).fetchone()
            is not None
        )


class PeerGate:
    """Share one bounded read-only observation across lanes and yield to returning callers."""

    def __init__(self, observer):
        self.observer = observer
        self.lock = threading.Lock()
        self.expires = 0
        self.peers = {}

    def __call__(self, backend):
        with self.lock:
            if time.monotonic() >= self.expires:
                try:
                    snapshot = subprocess.check_output(
                        [sys.executable, str(self.observer)], timeout=18
                    )
                    self.peers = json.loads(snapshot)["workloads"]
                except (OSError, ValueError, KeyError, subprocess.SubprocessError):
                    self.peers = {}
                self.expires = time.monotonic() + 30
            return peer_available(self.peers, backend)


def peer_available(peers, backend):
    def metric(workload, name):
        peer = peers.get(workload, {})
        return peer.get("observations", {}).get(name) if peer.get("fresh") else None

    if backend == "mac-metal":
        return all(
            metric(w, k) == 0
            for w, k in [
                ("cricket-indexer", "mac_active_workers"),
                ("immich-pet-tagger", "mac_active_workers"),
                ("knowledge-index/media-summary", "mac_in_flight"),
                (
                    "knowledge-index/caption-recovery",
                    "pending_recovery_assets_all_backends",
                ),
            ]
        )
    return (
        metric("frigate", "stats_endpoint_up") == 1
        and metric("knowledge-index/media-summary", "primary_in_flight") == 0
        and metric(
            "knowledge-index/caption-recovery", "pending_recovery_assets_all_backends"
        )
        == 0
    )


class YieldToPeer(Exception):
    """A higher-priority caller needs its lane back."""


def lane(root, backend, endpoint, deadline, available):
    """Finish an in-flight photo and surrender the lane when primary work returns."""

    def before_request():
        if (
            (root / "pause-group-activity").exists()
            or not available(backend)
            or primary_busy(root)
        ):
            raise YieldToPeer

    with closing(connect(root)) as db:
        failures = 0
        while (
            time.monotonic() < deadline
            and failures < 3
            and not (root / "pause-group-activity").exists()
            and available(backend)
            and not primary_busy(root)
        ):
            job = take(db, backend)
            if job is None:
                break
            asset, key, attempts = job
            start = time.monotonic()
            outcome = {"backend": backend, "response_format_version": 2}
            try:
                state = process(
                    root, asset, backend, endpoint, before_request=before_request
                )
                if state in {"saved", "reused"}:
                    record = json.loads(
                        (root / "reader-group-activity" / (asset + ".json")).read_text()
                    )
                    if record["input_hash"] != key or record["profile"] != PROFILE:
                        raise ValueError("Stale result")
                    outcome.update(
                        backend=record["backend"],
                        faces=len(record["people"]),
                        unclear_faces=sum(
                            not actions for actions in record["people"].values()
                        ),
                        actions=sum(map(len, record["people"].values())),
                    )
                    if outcome["actions"] == 0:
                        state = "withheld"
                        outcome["reason"] = "no_agreed_action"
                    else:
                        state = "complete" if state == "saved" else "reused"
                else:
                    outcome["reason"] = state
                    state = "deferred"
                failures = 0
            except YieldToPeer:
                with db:
                    db.execute(
                        "UPDATE jobs SET status='pending',outcome=NULL WHERE asset=?",
                        (asset,),
                    )
                return
            except (
                OSError,
                ValueError,
                KeyError,
                TypeError,
                IndexError,
                RuntimeError,
            ) as error:
                # Deterministic invalid responses stay visible. Back off transient errors.
                temporary = (
                    isinstance(error, (OSError, RuntimeError))
                    or str(error) == "Identity inventory requires refresh"
                )
                state = "deferred" if temporary and attempts < 2 else "error"
                outcome["reason"] = type(error).__name__ + (
                    ": " + str(error)[:80]
                    if isinstance(error, (KeyError, ValueError))
                    else ""
                )
                failures += 1
            outcome["seconds"] = round(time.monotonic() - start, 3)
            with db:
                db.execute(
                    "UPDATE jobs SET status=?,outcome=?,attempts=attempts+1,updated=? WHERE asset=? AND version=?",
                    (state, json.dumps(outcome), time.time(), asset, key),
                )


def run(root, rtx, mac_slots, rtx_slots, duration, observer):
    if not (
        0 <= mac_slots <= 3
        and 0 <= rtx_slots <= 3
        and mac_slots + rtx_slots > 0
        and duration > 0
    ):
        raise ValueError("Group lanes exceed the photo allocation")
    with (root / "group-activity.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        if (root / "pause-group-activity").exists() or primary_busy(root):
            return
        reconcile(root)
        with closing(connect(root)) as db, db:
            db.execute(
                "UPDATE jobs SET status='pending' WHERE status='deferred' AND updated<? AND attempts<3",
                (time.time() - 300,),
            )
            # Only a changed response constraint warrants replay of this earlier error.
            db.execute("""UPDATE jobs SET status='pending' WHERE status='error'
                AND json_extract(outcome,'$.backend')='rtx3070'
                AND json_extract(outcome,'$.reason')='ValueError: Expected one English action verb ending in -ing'
                AND json_extract(outcome,'$.response_format_version') IS NULL""")
        deadline = time.monotonic() + duration
        endpoints = [("mac-metal", MAC)] * mac_slots + [("rtx3070", rtx)] * rtx_slots
        available = PeerGate(observer)
        with ThreadPoolExecutor(len(endpoints)) as pool:
            tasks = [
                pool.submit(lane, root, backend, url, deadline, available)
                for backend, url in endpoints
            ]
            for result in tasks:
                result.result()


def status(root):
    with closing(
        sqlite3.connect((root / DATABASE).as_uri() + "?mode=ro", uri=True)
    ) as db:
        rows = db.execute(
            "SELECT status,coalesce(json_extract(outcome,'$.backend'),'unassigned'),count(*) FROM jobs GROUP BY 1,2"
        ).fetchall()
        counts = Counter()
        for state, _, n in rows:
            counts[state] += n
        return {
            "total": sum(counts.values()),
            "states": dict(counts),
            "backend": {b: n for st, b, n in rows if st == "complete"},
            "latest": db.execute("SELECT max(updated) FROM jobs").fetchone()[0] or 0,
        }


def report(root, host):
    import importlib

    metrics = importlib.import_module("photo-stage-metrics")
    data = status(root)
    values = data["states"]
    samples = {
        "knowledge_index_photo_stage_items": [
            (f',state="{state}"', values.get(state, 0))
            for state in (
                "pending",
                "running",
                "complete",
                "reused",
                "withheld",
                "error",
                "deferred",
            )
        ],
        "knowledge_index_photo_stage_backend_completed": [
            (f',backend="{backend}"', data["backend"].get(backend, 0))
            for backend in ("mac-metal", "rtx3070")
        ],
        "knowledge_index_photo_stage_completed_total": [
            ("", values.get("complete", 0))
        ],
        "knowledge_index_photo_stage_updated_timestamp_seconds": [("", data["latest"])],
    }
    lines = []
    for name, series in samples.items():
        kind, help_text = metrics.HELP[name]
        lines.extend([f"# HELP {name} {help_text}", f"# TYPE {name} {kind}"])
        lines.extend(
            f'{name}{{stage="{STAGE}"{label}}} {value}' for label, value in series
        )
    metrics.publish_textfile("\n".join(lines) + "\n", host, STAGE)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("--rtx")
    p.add_argument(
        "--observer",
        type=Path,
        default=Path(__file__).resolve().parents[2]
        / "perf"
        / "observe-shared-workloads.py",
    )
    p.add_argument("--mac-slots", type=int, default=3)
    p.add_argument("--rtx-slots", type=int, default=3)
    p.add_argument("--duration", type=int, default=600)
    p.add_argument("--status", action="store_true")
    p.add_argument("--metrics-host")
    args = p.parse_args()
    os.umask(0o077)
    if args.status:
        print(json.dumps(status(args.root)))
    elif args.metrics_host:
        report(args.root, args.metrics_host)
    elif args.rtx:
        run(
            args.root,
            args.rtx,
            args.mac_slots,
            args.rtx_slots,
            args.duration,
            args.observer,
        )
    else:
        p.error("choose a run or reporting mode")
