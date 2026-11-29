"""Refresh per-asset capture evidence from the authorized catalog and original headers.

The source fields are the camera's DateTimeOriginal and Takeout photoTakenTime.
An imported file clock or synchronized Immich timeline alone cannot qualify.
This operational evidence is replaceable; each refresh narrows to current scope.
"""

import argparse
import fcntl
import hashlib
import json
import os
import re
import shlex
import sqlite3
import subprocess
import tempfile
import time
from collections import Counter
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path


def classify(clock: dict | None, taken: int | None) -> dict:
    """Test two clocks with explicit timezone handling, preserving disagreements."""
    if not clock:
        return {"reliability": "unknown", "reason": "no_camera_original"}
    try:
        camera = datetime.strptime(clock["stamp"], "%Y:%m:%d %H:%M:%S")
        takeout = datetime.fromtimestamp(taken, UTC)
        if camera.year < 1800 or takeout.year < 1800:
            raise ValueError("sentinel")
        if camera.date() > (datetime.now(UTC) + timedelta(days=1)).date():
            return {"reliability": "conflict", "reason": "future_capture"}
        offset = clock.get("offset")
        if offset:
            if not re.fullmatch(r"[+-](?:0\d|1[0-4]):[0-5]\d", offset):
                raise ValueError("offset")
            camera_utc = datetime.fromisoformat(camera.isoformat() + offset)
            agrees = abs((camera_utc - takeout).total_seconds()) <= 60
        else:
            # Unknown camera zone. Never shift a timestamp into another year or
            # promote dates separated by more than a possible civil UTC offset.
            agrees = (
                camera.year == takeout.year
                and abs((camera - takeout.replace(tzinfo=None)).total_seconds())
                <= 14 * 3600
            )
    except (KeyError, ValueError, OverflowError, OSError, TypeError):
        return {"reliability": "unknown", "reason": "invalid_capture_metadata"}
    if not agrees:
        return {
            "reliability": "conflict",
            "reason": "camera_takeout_disagree",
            "camera_date": camera.date().isoformat(),
            "takeout_utc_date": takeout.date().isoformat(),
        }
    return {
        "date": camera.date().isoformat(),
        "reliability": "corroborated",
        "source": "original camera DateTimeOriginal + Takeout photoTakenTime",
        "semantic_kind": "capture",
    }


def inventory(root: Path) -> list:
    with closing(
        sqlite3.connect((root / "library.sqlite3").as_uri() + "?mode=ro", uri=True)
    ) as db:
        db.execute(
            "ATTACH DATABASE ? AS i",
            ((root / "reader-identity.sqlite3").as_uri() + "?mode=ro",),
        )
        db.execute("BEGIN")
        owner, lib, stamp = db.execute(
            "SELECT owner,library,observed FROM i.metadata"
        ).fetchone()
        if not 0 <= time.time() - stamp <= 900 or db.execute(
            "SELECT owner,library FROM scope"
        ).fetchone() != (owner, lib):
            raise ValueError("Stale or out-of-scope identity inventory")
        if "path" in {r[1] for r in db.execute("PRAGMA i.table_info(photos)")}:
            return db.execute("""SELECT i.asset,i.path,i.checksum FROM i.photos i
                WHERE i.path IS NOT NULL AND EXISTS(SELECT 1 FROM i.faces f WHERE f.photo=i.asset)
                ORDER BY i.path,i.asset""").fetchall()
        return db.execute("""SELECT p.id,p.path,p.checksum FROM photos p
            JOIN i.photos i ON i.asset=p.id AND i.checksum=p.checksum
            WHERE EXISTS(SELECT 1 FROM i.faces f WHERE f.photo=p.id)
            ORDER BY p.path,p.id""").fetchall()


def collect(
    root: Path,
    limit: int,
    target: Path,
    *,
    sample: int | None = None,
    host: str | None = None,
) -> dict:
    """Probe at most limit new headers and atomically publish one scoped snapshot."""
    root = root.resolve()
    target = target.resolve()
    if (
        limit < 1
        or sample is not None
        and (sample < 1 or target == root / "age-capture-evidence.json")
    ):
        raise ValueError("Invalid probe bounds or pilot output")
    previous = json.loads(target.read_text()) if target.exists() else {}
    start = time.monotonic()
    observed_start = time.time()
    selected = inventory(root)
    inventory_seconds = time.monotonic() - start
    if sample is not None:
        selected = selected[:sample]
    if not host:
        binding = root / "age-capture-host.txt"
        host = (
            binding.read_text().strip()
            if binding.exists()
            else "root@pumped-piglet.maas"
        )
    if not re.fullmatch(r"(?:[a-zA-Z0-9_]+@)?[a-zA-Z0-9][a-zA-Z0-9.-]*", host):
        raise ValueError("Invalid storage host")
    rows = [
        [asset, path, checksum, previous.get(asset, {}).get("version")]
        for asset, path, checksum in selected
    ]
    program = Path(__file__).with_name("age_capture_host.py").read_text()
    remote = (
        "set -a; . /etc/default/photo-enrichment-worker; exec timeout 45m nice -n 15 ionice -c 3 "
        "/opt/photo-enrichment/current/venv/bin/python -c " + shlex.quote(program)
    )
    command = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=8", host, remote]
    facts, counts = {}, Counter()
    stages = {"native_inventory_seconds": inventory_seconds}
    reasons = Counter()
    progress_path = (
        root / "age-capture-progress.json"
        if target == root / "age-capture-evidence.json"
        else None
    )

    def save_json(path, value):
        data = json.dumps(value, separators=(",", ":"), sort_keys=True).encode()
        fd, name = tempfile.mkstemp(dir=path.parent, prefix=".age-capture-")
        try:
            with os.fdopen(fd, "wb") as tmp:
                tmp.write(data)
                tmp.flush()
                os.fsync(tmp.fileno())
            os.replace(name, path)
        finally:
            Path(name).unlink(missing_ok=True)
        return hashlib.sha256(data).hexdigest()

    def publish_progress(final=False, digest=None):
        metrics = dict(
            counts,
            processed=len(facts),
            total=len(selected),
            processed_all=final,
            pending=len(selected) - len(facts) + reasons["deferred"],
            elapsed_seconds=round(time.monotonic() - start, 3),
            status_reasons=dict(reasons),
            inference_calls=0,
            observed_start=observed_start,
            observed=time.time(),
            profile="camera-takeout-v1",
            stage_timings=dict(stages),
            host_reader_sha256=hashlib.sha256(program.encode()).hexdigest(),
        )
        if digest:
            metrics["snapshot_sha256"] = digest
        if progress_path:
            save_json(progress_path, metrics)
        return metrics

    def replies():
        with (
            tempfile.TemporaryFile(mode="w+") as request,
            tempfile.TemporaryFile(mode="w+") as errors,
        ):
            json.dump({"rows": rows, "limit": limit}, request)
            request.seek(0)
            child = subprocess.Popen(
                command, stdin=request, stdout=subprocess.PIPE, stderr=errors, text=True
            )
            try:
                for line in child.stdout:
                    if line.startswith("{"):
                        summary = json.loads(line)
                        if set(summary) != {"stage_timings"}:
                            raise ValueError("Unexpected capture telemetry")
                        stages.update(summary["stage_timings"])
                    else:
                        yield line
                if child.wait():
                    errors.seek(0)
                    raise RuntimeError(
                        "Catalog/header reader failed: " + errors.read()[-400:]
                    )
            finally:
                child.stdout.close()
                if child.poll() is None:
                    child.kill()
                child.wait()

    for expected, line in zip(selected, replies(), strict=True):
        try:
            asset, checksum, record = json.loads(line)
        except ValueError as error:
            raise ValueError(
                "Malformed catalog response: " + str(repr(line[:40]))
            ) from error
        if (asset, checksum) != (expected[0], expected[2]):
            raise ValueError("Unexpected source binding in reply")
        if record.get("reuse"):
            fact = previous.get(asset, {})
            if (
                fact.get("checksum") != checksum
                or fact.get("version") != record["reuse"]
            ):
                raise ValueError("Cached capture evidence changed")
            counts["reused"] += 1
        elif record.get("reason"):
            fact = {
                "reliability": "unknown",
                "reason": record["reason"],
                "checksum": checksum,
            }
            if record.get("version"):
                fact["version"] = record["version"]
        else:
            fact = classify(record["clock"], record["taken"])
            fact.update(checksum=checksum, version=record["version"])
            counts["read_headers"] += 1
        counts[fact["reliability"]] += 1
        if fact.get("reason"):
            reasons[fact["reason"]] += 1
        facts[asset] = fact
        if len(facts) % 1000 == 0:
            if len(facts) >= len(previous):
                save_json(
                    target, facts
                )  # Publish reviewed rows within this bounded scope.
            publish_progress()
            print(
                json.dumps(dict(counts, processed=len(facts), total=len(selected))),
                flush=True,
            )
    begin = time.monotonic()
    digest = save_json(target, facts)
    stages["final_publication_seconds"] = time.monotonic() - begin
    return publish_progress(final=True, digest=digest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument(
        "--host",
        help="Inventory-verified Proxmox photo storage host for local header reads",
    )
    parser.add_argument("--limit", type=int, default=100000)
    parser.add_argument(
        "--sample", type=int, help="Small validation cohort; requires alternate output"
    )
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    target = args.output or args.root / "age-capture-evidence.json"
    with open(str(target) + ".lock", "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        print(
            json.dumps(
                collect(
                    args.root, args.limit, target, sample=args.sample, host=args.host
                ),
                sort_keys=True,
            )
        )
