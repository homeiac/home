"""Hot-reload per-backend concurrency; drain extras without dropping in-flight results."""

import argparse
import base64
import fcntl
import hashlib
import json
import logging
import re
import signal
import sqlite3
import subprocess
import time
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import nullcontext
from pathlib import Path
from typing import TYPE_CHECKING
from uuid import uuid4

if TYPE_CHECKING:
    from .telemetry import RunTelemetry

from .analyze import VERSION
from .face_context import for_window
from .face_context import load as load_faces
from .jobs import claim, failed, heartbeat
from .kit_context import nearby
from .ledger import Conflict, Ledger, encoded
from .prepare import save_private
from .reconcile import reconcile
from .tracking import advance, reviewed_reference, with_anchor
from .trial import INTERPRETATION_VERSION, analyze_one, interpret


def available_memory() -> int | None:
    """Read host pressure without launching a diagnostic subprocess for every dispatch."""
    path = Path("/proc/meminfo")
    if not path.exists():
        return None
    for line in path.read_text().splitlines():
        if line.startswith("MemAvailable:"):
            return int(line.split()[1]) * 1024
    return None


def policy(path: Path) -> dict:
    """Validate runtime bounds before accepting a desired worker count."""
    value = json.loads(path.read_text())
    if type(value.get("enabled")) is not bool or not isinstance(
        value.get("backends"), dict
    ):
        raise ValueError("Invalid runtime policy")
    if len(value["backends"]) > 3 or any(
        not re.fullmatch(r"[a-z][a-z0-9_]{0,31}", name) for name in value["backends"]
    ):
        raise ValueError("Invalid backend names or too many backends")
    for backend in value["backends"].values():
        maximum = backend["max_workers"]
        desired = backend["workers"]
        if (
            type(maximum) is not int
            or not 1 <= maximum <= 20
            or type(desired) is not int
            or not 0 <= desired <= maximum
        ):
            raise ValueError("Worker count exceeds configured resource bound")
    allowed = value.get("allowed_assets")
    version = value.get("analysis_version", "cricket-v1")
    if not isinstance(version, str) or not re.fullmatch(
        r"[a-zA-Z0-9_-]{1,64}", version
    ):
        raise ValueError("Invalid analysis version")
    if allowed is not None and (
        not isinstance(allowed, list)
        or not all(isinstance(a, str) and a for a in allowed)
    ):
        raise ValueError("Invalid pilot scope")
    return value


def metrics(path: Path, status: dict) -> None:
    """Publish only low-cardinality aggregate progress to the existing node exporter."""
    lines = [
        "# HELP cricket_heartbeat_timestamp_seconds Last worker heartbeat",
        "# TYPE cricket_heartbeat_timestamp_seconds gauge",
        f"cricket_heartbeat_timestamp_seconds {status['time']}",
        "# HELP cricket_source_minutes_complete Completed source video minutes",
        "# TYPE cricket_source_minutes_complete gauge",
        f"cricket_source_minutes_complete {status['source_minutes_complete']}",
        "# TYPE cricket_pressure_paused gauge",
        f"cricket_pressure_paused {int(status['pressure_paused'])}",
        "# TYPE cricket_jobs gauge",
        "# TYPE cricket_workers gauge",
    ]
    for state in ("queued", "running", "complete", "error"):
        lines.append(f'cricket_jobs{{state="{state}"}} {status["jobs"].get(state, 0)}')
    for kind in ("desired", "active"):
        for backend, count in status[kind].items():
            lines.append(
                f'cricket_workers{{backend="{backend}",kind="{kind}"}} {count}'
            )
    temporary = path.with_suffix(".tmp")
    temporary.write_text("\n".join(lines) + "\n")
    temporary.chmod(0o644)
    temporary.replace(path)


def process(
    ledger: Ledger,
    album: dict,
    job: dict,
    backend: dict,
    evidence: Path,
    state: Path,
    portrait: str | None,
    telemetry: "RunTelemetry | None" = None,
) -> dict:
    """Checkpoint each window, then reconcile proposals and complete the lease atomically."""
    job = {**job, "execution_id": uuid4().hex}
    with (
        telemetry.stage(
            "analyze",
            backend["resource"],
            parent=job.get("trace_context"),
            job=job,
            whole_job=True,
        )
        if telemetry
        else nullcontext()
    ):
        return _process(
            ledger, album, job, backend, evidence, state, portrait, telemetry
        )


def _process(
    ledger: Ledger,
    album: dict,
    job: dict,
    backend: dict,
    evidence: Path,
    state: Path,
    portrait: str | None,
    telemetry: "RunTelemetry | None",
) -> dict:
    """Keep telemetry stages separate from model success and publication verification."""
    with (
        telemetry.stage("load-evidence", backend["resource"])
        if telemetry
        else nullcontext()
    ):
        prepared = json.loads((evidence / (job["asset"] + ".json")).read_text())
    face_registry = load_faces(evidence, job)
    manual_reference = reviewed_reference(
        ledger, job["owner"], album["id"], job, prepared, album["default_batter"]
    )
    kit_context = nearby(
        ledger,
        job["owner"],
        album["id"],
        album["default_batter"],
        job["asset"],
        prepared.get("identity_context", {}),
    )
    items = []
    config_hash = hashlib.sha256(
        encoded(
            {
                "version": VERSION,
                "backend": {k: backend[k] for k in ("model", "api")},
                "evidence": prepared["cache_key"],
                "portrait": portrait,
                "kit_context": kit_context,
                "manual_reference": manual_reference,
                "face_registry": face_registry,
            }
        ).encode()
    ).hexdigest()
    interpretation_scope = {
        "version": INTERPRETATION_VERSION,
        "owner": job["owner"],
        "album": album["id"],
        "default_batter": album["default_batter"],
        "rule_revision": album.get("rule_revision", 1),
    }
    interpretation_hash = hashlib.sha256(
        encoded(interpretation_scope).encode()
    ).hexdigest()
    track_anchor = None
    # Determine the original subject before filling ANY partial-cache gap.
    # Otherwise a changed rule could write a new first window into an old chain.
    subjects = set()
    for index in range(len(prepared["windows"])):
        cached = state / "answers" / job["asset"] / config_hash / f"{index}.json"
        if cached.exists():
            saved = json.loads(cached.read_text())
            if (
                not saved.get("model_subject")
                and interpretation_scope["rule_revision"] != 1
            ):
                raise ValueError(
                    "Legacy model subject missing after a rule change; explicit evidence recovery required"
                )
            subjects.add(saved.get("model_subject", album["default_batter"]))
    if len(subjects) > 1:
        raise ValueError("Inconsistent model subjects in retained window chain")
    model_subject = next(iter(subjects)) if subjects else album["default_batter"]
    for index, window in enumerate(prepared["windows"]):
        window = with_anchor(window, track_anchor or manual_reference, job)
        window["kit_context"] = kit_context
        window["immich_faces"] = for_window(face_registry, window)
        target = state / "answers" / job["asset"] / config_hash / f"{index}.json"
        window_digest = hashlib.sha256(encoded(window).encode()).hexdigest()
        if target.exists():
            answer = json.loads(target.read_text())
            if answer.get("model_window_digest", window_digest) != window_digest:
                raise ValueError(
                    "Cached model window differs; explicit evidence recovery required"
                )
            if (
                not answer.get("model_subject")
                and interpretation_scope["rule_revision"] != 1
            ):
                raise ValueError(
                    "Legacy model subject missing after a rule change; explicit evidence recovery required"
                )
            original_subject = answer.get("model_subject", album["default_batter"])
            if model_subject is not None and original_subject != model_subject:
                raise ValueError("Inconsistent model subjects in retained window chain")
            model_subject = original_subject
        else:
            if model_subject is None:
                model_subject = album["default_batter"]
            with (
                telemetry.stage(
                    "classify",
                    backend["resource"],
                    job=job,
                    inference_window={
                        "index": index,
                        "count": len(prepared["windows"]),
                        "start_s": window["start"],
                        "end_s": window["end"],
                        "analysis_digest": config_hash,
                        "preparation_digest": prepared["cache_key"],
                    },
                )
                if telemetry
                else nullcontext()
            ):
                answer = analyze_one(
                    {"asset": job, "window": window},
                    backend,
                    model_subject,
                    portrait,
                    **({"caller_headers": telemetry.headers()} if telemetry else {}),
                )
            answer["interpretation_version"] = INTERPRETATION_VERSION
            answer["model_subject"] = model_subject
            answer["model_window_digest"] = window_digest
            answer["interpretation_scope"] = (
                interpretation_scope
                if model_subject == album["default_batter"]
                else None
            )
            save_private(target, answer)
        anchor_proposals = answer["proposals"]
        if answer.get("interpretation_scope") != interpretation_scope:
            # Original model inputs and their subject/anchor chain remain fixed;
            # app-rule edits create separate deterministic interpretations.
            interpreted = (
                state
                / "interpretations"
                / job["asset"]
                / config_hash
                / interpretation_hash
                / f"{index}.json"
            )
            if interpreted.exists():
                answer = json.loads(interpreted.read_text())
            else:
                if not isinstance(answer.get("raw"), str):
                    raise ValueError(
                        "Retained model response missing; explicit evidence recovery required"
                    )
                answer = interpret(
                    answer["raw"],
                    {"asset": job, "window": window},
                    album["default_batter"],
                    reference=bool(portrait),
                    model_subject=model_subject,
                )
                answer["model_response_reused"] = True
                answer["interpretation_scope"] = interpretation_scope
                save_private(interpreted, answer)
        items.extend(answer["proposals"])
        track_anchor = advance(anchor_proposals, job, window, model_subject)
        heartbeat(ledger, job, index + 1)
    with (
        telemetry.stage("reconcile", backend["resource"])
        if telemetry
        else nullcontext()
    ):
        return reconcile(
            ledger,
            job["owner"],
            album["id"],
            job["asset"],
            job["fingerprint"],
            items,
            model=backend["model"],
            version=job["version"],
            run=hashlib.sha256(
                encoded(
                    {
                        "model_inputs": config_hash,
                        "interpretation": interpretation_hash,
                    }
                ).encode()
            ).hexdigest(),
            lease=job["lease"],
        )


def export(ledger: Ledger, folder: Path) -> None:
    """Publish effective rows, including immediate corrections, as an atomic private snapshot."""
    with ledger.connect() as db:
        albums = [dict(row) for row in db.execute("SELECT * FROM albums")]
    for album in albums:
        save_private(
            folder / (album["id"] + ".json"),
            {
                "owner": album["owner"],
                "album": album["id"],
                "events": ledger.list_events(album["owner"], album["id"]),
            },
        )


def main() -> None:
    """Run a single local dispatcher and save aggregate desired/active telemetry."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ledger", type=Path, required=True)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--state", type=Path, required=True)
    parser.add_argument("--policy", type=Path, required=True)
    parser.add_argument("--portrait", type=Path)
    parser.add_argument("--version", default="cricket-v1")
    parser.add_argument("--prom", type=Path)
    parser.add_argument("--until-idle", action="store_true")
    parser.add_argument(
        "--telemetry-session",
        type=Path,
        help="Existing shared-workload media session; requires declared backend resource mappings",
    )
    args = parser.parse_args()
    telemetry = None
    if args.telemetry_session:
        from .telemetry import RunTelemetry

        telemetry = RunTelemetry(args.telemetry_session)
        required = {"ingest", "load-evidence", "analyze", "classify", "reconcile"}
        if not required <= set(telemetry.session["stages"]):
            raise ValueError("Declare all cricket analysis stages before dispatch")
        initial = policy(args.policy)
        if any(
            b.get("resource") not in telemetry.session["resources"]
            for b in initial["backends"].values()
        ):
            raise ValueError(
                "Map each backend to a declared shared resource before dispatch"
            )
        telemetry.bind_configuration({"analysis_version": args.version, **initial})
    args.state.mkdir(parents=True, exist_ok=True, mode=0o700)
    fence = (args.state / "worker.lock").open("a")
    fcntl.flock(fence, fcntl.LOCK_EX | fcntl.LOCK_NB)
    ledger = Ledger(args.ledger)
    with ledger.connect() as db:
        albums = [dict(row) for row in db.execute("SELECT * FROM albums")]
    if len(albums) != 1:
        raise ValueError("Dispatcher requires one scoped album")
    album = albums[0]
    portrait = (
        base64.b64encode(args.portrait.read_bytes()).decode() if args.portrait else None
    )
    stopping = False

    def stop(*_: object) -> None:
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    running: dict[Future, tuple[str, dict]] = {}
    started = time.monotonic()
    completed = 0
    errors = 0
    pressure_until = 0.0
    with ThreadPoolExecutor(max_workers=60) as pool:
        while True:
            for future, (name, job) in list(running.items()):
                if not future.done():
                    continue
                try:
                    future.result()
                    completed += 1
                except (
                    OSError,
                    ValueError,
                    KeyError,
                    TypeError,
                    subprocess.SubprocessError,
                    RuntimeError,
                    sqlite3.Error,
                ) as error:
                    try:
                        failed(ledger, job, type(error).__name__)
                    except Conflict:
                        # A reclaimed lease belongs to its new worker, including failure state.
                        pass
                    errors += 1
                    logging.getLogger(__name__).warning(
                        "Cricket job failed on %s: %s", name, type(error).__name__
                    )
                del running[future]
            try:
                config = policy(args.policy)
                if telemetry and any(
                    b.get("resource") not in telemetry.session["resources"]
                    for b in config["backends"].values()
                ):
                    raise ValueError("Changed backend resource mapping")
                if telemetry:
                    telemetry.bind_configuration(
                        {"analysis_version": args.version, **config}
                    )
            except (OSError, ValueError, KeyError, TypeError):
                config = {"enabled": False, "backends": {}}
            version = config.get("analysis_version", args.version)
            active = {
                name: sum(n == name for n, _ in running.values())
                for name in set(config["backends"]) | {n for n, _ in running.values()}
            }
            memory = available_memory()
            if memory is not None and memory < 512 * 1024**2:
                pressure_until = time.monotonic() + 60
            pressure = time.monotonic() < pressure_until
            desired = {
                name: config["backends"].get(name, {}).get("workers", 0)
                if config["enabled"] and not stopping and not pressure
                else 0
                for name in active
            }
            for name, backend in config["backends"].items():
                for _ in range(max(0, desired[name] - active[name])):
                    with (
                        telemetry.stage("ingest", backend["resource"])
                        if telemetry
                        else nullcontext()
                    ):
                        job = claim(
                            ledger,
                            album["owner"],
                            album["id"],
                            version,
                            args.evidence,
                            allowed=set(config["allowed_assets"])
                            if config.get("allowed_assets") is not None
                            else None,
                            trace_context=telemetry.headers() if telemetry else None,
                        )
                    if job is None:
                        break
                    future = pool.submit(
                        process,
                        ledger,
                        album,
                        job,
                        backend,
                        args.evidence,
                        args.state,
                        portrait,
                        telemetry,
                    )
                    running[future] = (name, job)
                    active[name] += 1
            with ledger.connect() as db:
                states = dict(
                    db.execute(
                        "SELECT state,count(*) FROM jobs WHERE version=? GROUP BY state",
                        (version,),
                    )
                )
                minutes = db.execute(
                    "SELECT coalesce(sum(a.duration),0)/60 FROM jobs j JOIN assets a ON a.owner=j.owner AND a.id=j.asset WHERE j.version=? AND j.state='complete'",
                    (version,),
                ).fetchone()[0]
            report = {
                "analysis_version": version,
                "time": time.time(),
                "desired": desired,
                "active": active,
                "jobs": states,
                "source_minutes_complete": minutes,
                "pressure_paused": pressure,
                "scope_assets": len(config["allowed_assets"])
                if config.get("allowed_assets") is not None
                else "album",
                "host_memory_available_bytes": memory,
                "completed_this_run": completed,
                "errors_this_run": errors,
                "elapsed": time.monotonic() - started,
                "telemetry_healthy": not telemetry.exporter.failed
                if telemetry
                else None,
            }
            save_private(args.state / "status.json", report)
            if args.prom:
                metrics(args.prom, report)
            export(ledger, args.state / "effective")
            if not running and (stopping or args.until_idle):
                break
            time.sleep(2)
    fence.close()
    if telemetry:
        telemetry.shutdown()


if __name__ == "__main__":
    main()
