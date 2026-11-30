"""Incremental accepted-output attribution over the existing operational queue.

The private cache is a disposable validation accelerator, never output authority.
The current source, accepted output, stage and immutable provenance must agree.
"""

from collections import Counter
import hashlib
import json
import math
import os
from pathlib import Path
import sqlite3
import stat
import tempfile
import time
from typing import Any

BACKENDS = frozenset(("still-fawn-host/cpu", "mac-cpu", "still-fawn-vm108/cpu", "chief-horse-host/cpu",
                      "fun-bedbug-ct112/cpu", "pve-vm107/cpu"))
MAX_PROVENANCE_BYTES = 1 << 20
MAX_SNAPSHOT_BYTES = 16 << 20
MAX_CACHE_BYTES = 8 << 20
WINDOW_SECONDS = 900


def _sha(value: Any) -> bool:
    return isinstance(value, str) and len(value) == 64 and all(c in "0123456789abcdef" for c in value)


def _signature(value: os.stat_result) -> list[int]:
    if not stat.S_ISREG(value.st_mode):
        raise ValueError("regular_provenance_required")
    return [value.st_dev, value.st_ino, value.st_size, value.st_mtime_ns, value.st_ctime_ns]


def _load_cache(path: Path | None) -> dict:
    if path is None:
        return {}
    try:
        signature = _signature(path.lstat())
        if signature[2] > MAX_CACHE_BYTES:
            return {}
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
        with os.fdopen(fd, "rb") as stream:
            if _signature(os.fstat(stream.fileno())) != signature:
                return {}
            raw = stream.read(MAX_CACHE_BYTES + 1)
        if len(raw) > MAX_CACHE_BYTES:
            return {}
        value = json.loads(raw)
        if value.get("schema") != "video-execution-validation-v1" or not isinstance(value.get("entries"), dict):
            return {}
        return value["entries"]
    except (OSError, ValueError, TypeError, AttributeError):
        return {}


def _save_cache(path: Path | None, entries: dict) -> bool:
    """Atomically replace only a caller-provisioned reporter cache; failure is optional."""
    if path is None:
        return False
    temporary = None
    try:
        if path.is_symlink():
            return False
        raw = json.dumps({"schema": "video-execution-validation-v1", "entries": entries}).encode()
        if len(raw) > MAX_CACHE_BYTES:
            return False
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
            temporary = Path(stream.name)
            os.fchmod(stream.fileno(), 0o600)
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        temporary = None
        return True
    except OSError:
        return False
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def read_counts(db: sqlite3.Connection, total: int, cache_path: Path | None = None,
                observed: float | None = None) -> dict[str, Any]:
    """Use one native SQL snapshot; count every complete job once or as unknown.

    Rates count original native acceptance times in a fixed 15-minute window,
    never changes caused by legacy attribution migration or verification order.
    Unattributed executors retain an unknown-backend component when time is known.
    """
    started = time.monotonic()
    now = time.time() if observed is None else observed
    old_cache = _load_cache(cache_path)
    cache = {}
    stats = {"proof_reads": 0, "proof_bytes": 0, "cache_hits": 0}
    def result(counts, reason, recent=None, rate_available=False):
        saved = _save_cache(cache_path, cache)
        return {"counts": counts, "reason": reason, "recent": dict(recent or {}),
                "window_seconds": WINDOW_SECONDS, "rate_available": rate_available, "cache_saved": saved,
                "verification": {**stats, "elapsed_seconds": time.monotonic() - started}}
    if total == 0:
        return result({"unknown": 0}, "empty_scope", rate_available=True)
    try:
        jobs = db.execute("SELECT asset,source_version,evidence_manifest,access_observed FROM jobs WHERE state='complete' ORDER BY asset,source_version,evidence_manifest").fetchall()
        rows = db.execute("""SELECT e.asset,e.source_version,e.stage,e.profile,
            e.output_reference,e.output_sha256,e.execution_backend,
            e.provenance_reference,e.provenance_sha256,e.accepted_at
            FROM temporal_execution e JOIN temporal_stages s
            ON s.asset=e.asset AND s.source_version=e.source_version
            AND s.stage=e.stage AND s.profile=e.profile
            AND s.reference=e.output_reference AND s.digest=e.output_sha256
            WHERE e.stage='joints'""").fetchall()
    except sqlite3.Error:
        return result({"unknown": total}, "authority_unavailable")
    if len(jobs) != total or len({row[0] for row in jobs}) != len(jobs):
        return result({"unknown": total}, "scope_mismatch")
    candidates: dict[tuple[str, str, str], list[tuple]] = {}
    for row in rows:
        candidates.setdefault((row[0], row[1], row[4]), []).append(row)
    counts: Counter[str] = Counter()
    recent: Counter[str] = Counter()
    budget = {"remaining": MAX_SNAPSHOT_BYTES}
    rate_available = True
    for asset, version, output, native_accepted in jobs:
        matches = candidates.get((asset, version, output), [])
        backend = "unknown"
        if len(matches) == 1:
            try:
                row = matches[0]
                if (type(row[9]) not in (int, float) or not math.isfinite(row[9])
                        or not 0 < row[9] <= now or row[9] != native_accepted):
                    raise ValueError("execution_time")
                backend = verify_provenance(row, budget, old_cache, cache, stats)
            except (OSError, ValueError, TypeError, KeyError):
                pass
        counts[backend] += 1
        if (type(native_accepted) not in (int, float) or not math.isfinite(native_accepted)
                or not 0 < native_accepted <= now):
            rate_available = False
        else:
            recent.setdefault(backend, 0)
            if now - WINDOW_SECONDS < native_accepted <= now:
                recent[backend] += 1
    return result(dict(counts), "partial" if counts["unknown"] else "verified",
                  recent if rate_available else {}, rate_available)


def verify_provenance(row: tuple, budget: dict, old_cache: dict,
                      cache: dict, stats: dict) -> str:
    """Recheck file identity; hash only new/revised bounded receipts."""
    asset, version, stage, profile, output, digest, backend, reference, proof_digest, accepted = row
    if backend not in BACKENDS or not profile or not _sha(digest) or not _sha(proof_digest):
        raise ValueError("execution_binding")
    key = hashlib.sha256(json.dumps(row).encode()).hexdigest()
    signature = _signature(Path(reference).lstat())
    expected_cache = {"signature": signature, "backend": backend}
    if old_cache.get(key) == expected_cache:
        cache[key] = expected_cache
        stats["cache_hits"] += 1
        return backend
    if budget["remaining"] <= 0:
        raise ValueError("provenance_read_budget")
    limit = min(MAX_PROVENANCE_BYTES + 1, budget["remaining"])
    fd = os.open(reference, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    with os.fdopen(fd, "rb") as stream:
        if _signature(os.fstat(stream.fileno())) != signature:
            raise ValueError("provenance_race")
        raw = stream.read(limit)
        stats["proof_reads"] += 1
        stats["proof_bytes"] += len(raw)
        budget["remaining"] -= len(raw)
        if _signature(os.fstat(stream.fileno())) != signature:
            raise ValueError("provenance_race")
    if len(raw) == limit or len(raw) > MAX_PROVENANCE_BYTES or hashlib.sha256(raw).hexdigest() != proof_digest:
        raise ValueError("provenance_digest_or_budget")
    proof = json.loads(raw)
    expected = {"schema": "temporal-execution-origin-v1", "asset": asset,
                "source_version": version, "stage": stage, "profile": profile,
                "output_reference": output, "output_sha256": digest,
                "execution_backend": backend}
    if (not isinstance(proof, dict) or any(proof.get(k) != v for k, v in expected.items())
            or not isinstance(proof.get("evidence"), dict) or not proof["evidence"]):
        raise ValueError("provenance_binding")
    cache[key] = expected_cache
    return backend
