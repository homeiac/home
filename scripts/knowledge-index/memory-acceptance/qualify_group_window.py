"""Read back saved group decisions through the local authenticated reader and current native identity.

Every output is private. A verified photo has at least one two-pass action and its
saved native actor/action/target bindings are visible in the served reader card.
This measures structural delivery, not ground truth or canonical publication.
"""

import argparse
import hashlib
import importlib.util
import itertools
import json
import math
import os
import re
import statistics
import subprocess
import time
from collections import Counter, defaultdict
from contextlib import closing
from http.client import HTTPConnection
from pathlib import Path
from urllib.parse import urlencode
from uuid import UUID

from group_activity import PROFILE, predicate, source_key
from group_activity_worker import eligible
from group_queue import peer_available
from group_window import DEFAULT_ROOT, read_db, save
from openlabel_album import stable_id

TERMINAL = {"complete", "reused", "withheld", "error"}
QUALIFIER_SHA256 = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
BACKENDS = ("mac-metal", "rtx3070")
SECOND = 1_000_000_000


def require(condition, message):
    if not condition:
        raise ValueError(message)


def fingerprint(value):
    return hashlib.sha256(value).hexdigest()


def read_card(root, asset):
    connection = HTTPConnection("127.0.0.1", 19482, timeout=5)
    try:
        connection.request(
            "GET",
            "/?" + urlencode({"asset": str(UUID(asset))}),
            headers={"Cookie": "library=" + (root / "reader.key").read_text()},
        )
        response = connection.getresponse()
        require(response.status == 200, f"local reader HTTP {response.status}")
        require(response.headers.get("Cache-Control") == "no-store", "cache policy")
        body = response.read(4_000_001)
    finally:
        connection.close()
    require(len(body) <= 4_000_000, "reader card too large")
    match = re.search(
        rb'<script id="scenes" type="application/json">(.*?)</script>', body, re.DOTALL
    )
    require(match is not None, "reader card missing")
    cards = json.loads(match[1])
    require(len(cards) == 1 and cards[0]["asset"] == asset, "wrong reader asset")
    return cards[0]


def native_bindings(root, asset):
    with closing(read_db(root / "library.sqlite3")) as db:
        db.execute(
            "ATTACH DATABASE ? AS ident",
            ((root / "reader-identity.sqlite3").as_uri() + "?mode=ro",),
        )
        db.execute("BEGIN")
        owner, library, observed = db.execute(
            "SELECT owner,library,observed FROM ident.metadata"
        ).fetchone()
        require(
            0 <= time.time() - observed <= 900
            and db.execute("SELECT owner,library FROM scope").fetchone()
            == (owner, library),
            "missing fresh in-scope native identity",
        )
        row = db.execute(
            """SELECT p.checksum,r.card FROM photos p JOIN ident.photos i
            ON p.id=i.asset AND p.checksum=i.checksum LEFT JOIN reviewed r ON r.photo=p.id
            WHERE p.id=?""",
            (asset,),
        ).fetchone()
        require(
            row is not None and eligible(json.loads(row[1] or "{}")),
            "source ineligible or absent",
        )
        occurrences = db.execute(
            "SELECT face,box,person,name FROM ident.faces WHERE photo=?", (asset,)
        ).fetchall()
        faces = {fid: json.loads(box) for fid, box, _, _ in occurrences}
        assignments = {
            fid: (person, name or "Unnamed person")
            for fid, _, person, name in occurrences
        }
    return (
        source_key(asset, row[0], faces),
        faces,
        observed,
        json.loads(row[1] or "{}"),
        assignments,
    )


def verify_projection(card, decision, boxes, reviewed, assignments=None):
    group = card["group_activity"]
    native = {
        uid: face.get("immich_face_id") or face["face_id"]
        for uid, face in card["faces"].items()
        if face.get("immich_face_id") or face["face_namespace"] == "immich"
    }
    subjects = [native[row["subject"]] for row in group["observations"]]
    require(Counter(subjects) == Counter(boxes.keys()), "native actor roster differs")
    reviewed_spans = defaultdict(list)
    for original in reviewed.get("claims", []) + reviewed.get("individual", []):
        reviewed_spans[original["subject"]].extend(
            s for s in original["spans"] if "verb" in s
        )
    expected_groups = defaultdict(set)
    for row in group["observations"]:
        uid = row["subject"]
        fid = native[uid]
        if assignments is not None:
            require(
                (card["faces"][uid].get("person_id"), card["faces"][uid].get("name"))
                == assignments[fid],
                "current person assignment or display name differs",
            )
        cx, cy, w, h = card["faces"][uid]["box"]
        width, height = card["width"], card["height"]
        box = (
            (cx - w / 2) / width,
            (cy - h / 2) / height,
            (cx + w / 2) / width,
            (cy + h / 2) / height,
        )
        require(
            all(
                abs(a - max(0, min(1, b))) < 1e-5
                for a, b in zip(box, boxes[fid], strict=True)
            ),
            "reader native geometry differs",
        )
        spans = [s for s in row["spans"] if "verb" in s]
        projected = {s["id"]: s for s in spans}
        expected_ids = set()
        for action in decision["people"][fid]:
            occurrence = stable_id(card["asset"], PROFILE, fid, action["action"])
            saved = projected.get(occurrence)
            if saved is None:
                require(
                    any(
                        s["code"] == action["code"] and s in reviewed_spans[uid]
                        for s in spans
                    ),
                    "action absent without authoritative review",
                )
                continue
            require(saved["roles"] == {"actor": uid}, "action actor differs")
            require(
                saved["code"] == action["code"] == predicate(action["action"])[1],
                "predicate differs",
            )
            actual = [
                (p["role"], native[p["face"]]) for p in saved.get("participants", [])
            ]
            expected = [
                (p["preposition"] or "target", p["face"]) for p in action["targets"]
            ]
            require(
                Counter(actual) == Counter(expected), "directed participants differ"
            )
            expected_ids.add(occurrence)
            expected_groups[action["code"], tuple(sorted(expected))].add(fid)
        require(
            all(s["id"] in expected_ids or s in reviewed_spans[uid] for s in spans),
            "unexpected action in reader",
        )
    actual_groups = {}
    for clause in group["sentences"]:
        if clause.get("source") == "reviewed":
            require(
                any(
                    original["spans"] == clause["spans"]
                    for original in reviewed.get("claims", [])
                    + reviewed.get("individual", [])
                ),
                "unrecognized reviewed group claim",
            )
            continue
        verbs = [s for s in clause["spans"] if "verb" in s]
        require(len(verbs) == 1, "missing or repeated group predicate")
        verb = verbs[0]
        actors = {native[uid] for uid in verb["roles"].values()}
        targets = tuple(
            sorted((p["role"], native[p["face"]]) for p in verb["participants"])
        )
        if verb["verb"].endswith(" between"):
            order = sorted(boxes, key=lambda fid: boxes[fid][0] + boxes[fid][2])
            require(
                len(order) == 3
                and actors == {order[1]}
                and targets == (("photo left", order[0]), ("photo right", order[2])),
                "incorrect spatial actors or recipients",
            )
            actors, targets = set(order), ()
        key = (verb["code"], targets)
        require(key not in actual_groups, "duplicate shared predicate")
        actual_groups[key] = actors
    require(
        actual_groups == expected_groups, "group predicate actor/target sets differ"
    )
    return fingerprint(
        json.dumps(group, sort_keys=True, separators=(",", ":")).encode()
    )


def verify(root, out, asset, version, outcome, state, start, end):
    raw = (root / "reader-group-activity" / (str(UUID(asset)) + ".json")).read_bytes()
    decision = json.loads(raw)
    require(
        decision["profile"] == PROFILE
        and decision["scope"] == "two label orders agree",
        "profile or agreement scope changed",
    )
    require(
        decision["input_hash"] == version and decision["backend"] == outcome["backend"],
        "queue/artifact mismatch",
    )
    require(
        start <= decision["observed"] * SECOND <= end,
        "pre-existing or out-of-window output",
    )
    current, boxes, observed, reviewed, assignments = native_bindings(root, asset)
    require(
        current == version and set(decision["people"]) == set(boxes),
        "native source version changed",
    )
    actions = sum(len(items) for items in decision["people"].values())
    abstained = sum(not items for items in decision["people"].values())
    require(
        (len(boxes), actions, abstained)
        == (outcome["faces"], outcome["actions"], outcome["unclear_faces"]),
        "queue/artifact coverage mismatch",
    )
    require((state == "complete") == (actions > 0), "queue disposition mismatch")
    group_hash = verify_projection(
        read_card(root, asset), decision, boxes, reviewed, assignments
    )
    require(
        (root / "reader-group-activity" / (asset + ".json")).read_bytes() == raw,
        "artifact changed across readback",
    )
    latest = native_bindings(root, asset)
    require(
        (latest[0], latest[1], latest[3], latest[4])
        == (current, boxes, reviewed, assignments),
        "source changed across readback",
    )
    dest = out / "artifacts" / (asset + ".json")
    with dest.open("xb") as handle:
        handle.write(raw)
    return {
        "asset": asset,
        "version": version,
        "sha256": fingerprint(raw),
        "projection_sha256": group_hash,
        "identity_observed": observed,
        "faces": len(boxes),
        "unclear_faces": abstained,
        "actions": actions,
        "expected_two_pass_requests": 2 * math.ceil(len(boxes) / 4),
        "worker_timing": decision.get("timing"),
    }


def face_stratum(count):
    if count is None:
        return "unknown"
    for upper, name in ((1, "1"), (4, "2-4"), (8, "5-8"), (16, "9-16")):
        if count <= upper:
            return name
    return "17+"


def complexity_summary(rows):
    groups = defaultdict(list)
    for row in rows:
        groups[face_stratum(row.get("native_actor_slots"))].append(row)
    result = {}
    for band, selected in groups.items():
        times = sorted(
            r["seconds"]
            for r in selected
            if r["seconds"] is not None and r["status"] in TERMINAL
        )
        proofs = [r["readback"] for r in selected if r.get("readback")]
        result[band] = {
            "states": dict(Counter(r["status"] for r in selected)),
            "verified_photos": sum(
                r.get("readback") is not None and r["status"] == "complete"
                for r in selected
            ),
            "supported_actors": sum(p["faces"] - p["unclear_faces"] for p in proofs),
            "abstained_actors": sum(p["unclear_faces"] for p in proofs),
            "native_slots_on_unverified_attempts": sum(
                r.get("native_actor_slots") or 0
                for r in selected
                if not r.get("readback")
            ),
            "unknown_identity_attempts": sum(
                r.get("native_actor_slots") is None for r in selected
            ),
            "terminal_seconds_p50": statistics.median(times) if times else None,
            "terminal_seconds_p95": times[math.ceil(0.95 * len(times)) - 1]
            if times
            else None,
        }
    return result


def service_cost(rows):
    result = {}
    for backend in BACKENDS:
        spans = []
        waits = []
        for row in rows:
            proof = row.get("readback") or {}
            timing = proof.get("worker_timing")
            if row["backend"] != backend or timing is None:
                continue
            requests = timing["model_request_seconds"]
            require(
                len(requests) == proof["expected_two_pass_requests"],
                "instrumented request count mismatch",
            )
            pieces = [
                timing["thumbnail_read_seconds"],
                timing["decode_resize_seconds"],
                *requests,
            ]
            require(
                all(
                    type(v) in (int, float) and math.isfinite(v) and v >= 0
                    for v in pieces
                ),
                "invalid instrumentation",
            )
            require(
                sum(pieces) <= row["seconds"] + 0.005, "overlapping stage durations"
            )
            if row.get("peer_wait_s") is not None:
                waits.append(row["peer_wait_s"])
            spans.append(
                (row["seconds"], sum(requests), len(requests), pieces[0], pieces[1])
            )
        if spans:
            total, model, requests, thumbnail, decode = map(
                sum, zip(*spans, strict=True)
            )
            result[backend] = {
                "timed_output_photos": len(spans),
                "worker_seconds": total,
                "model_client_seconds": model,
                "model_request_count": requests,
                "preview_read_seconds": thumbnail,
                "decode_resize_seconds": decode,
                "other_worker_seconds": total - model - thumbnail - decode,
                "observed_peer_wait_seconds": sum(waits)
                if len(waits) == len(spans)
                else None,
                "model_client_share": model / total if total else None,
            }
    return result


def summarize(rows, seconds, remaining, start):
    counts = Counter(row["status"] for row in rows)
    checkpoints = Counter(row["backend"] for row in rows if row["status"] == "complete")
    positive = [
        row for row in rows if row.get("readback") and row["status"] == "complete"
    ]
    useful = Counter(row["backend"] for row in positive)
    done = [row for row in rows if row["status"] in TERMINAL]
    require(
        len({(r["asset"], r["version"]) for r in done}) == len(done),
        "multiple terminal writes per logical input",
    )
    proved = [row["readback"] for row in rows if row.get("readback")]
    valid_times = [
        row["seconds"] for row in done if isinstance(row["seconds"], (int, float))
    ]
    minute_bins = [0] * max(1, int(seconds // 60))
    for row in positive:
        idx = int((row["updated"] - start / SECOND) // 60)
        if 0 <= idx < len(minute_bins):
            minute_bins[idx] += 1
    strata = {}
    for backend in BACKENDS:
        selected = [r for r in rows if r["backend"] == backend]
        times = sorted(
            r["seconds"]
            for r in selected
            if r["status"] in TERMINAL and isinstance(r["seconds"], (int, float))
        )
        strata[backend] = {
            "dispositions": dict(Counter(r["status"] for r in selected)),
            "terminal_seconds_range": [times[0], times[-1]] if times else None,
            "seconds_p95": times[math.ceil(0.95 * len(times)) - 1] if times else None,
            "actor_slots": sum(
                r["readback"]["faces"] for r in selected if r.get("readback")
            ),
            "actor_slots_with_action": sum(
                r["readback"]["faces"] - r["readback"]["unclear_faces"]
                for r in selected
                if r.get("readback")
            ),
        }
    return {
        "backend_details": strata,
        "measured_service_cost": service_cost(rows),
        "by_native_face_count": complexity_summary(rows),
        "duration_s": seconds,
        "fixed_remaining_photos": remaining,
        "states": dict(counts),
        "new_complete_checkpoints": {b: checkpoints[b] for b in BACKENDS},
        "reader_verified_new_useful_photos": {b: useful[b] for b in BACKENDS},
        "reader_verified_photos_per_minute": len(positive) * 60 / seconds,
        "verified_actions": sum(r["actions"] for r in proved),
        "expected_two_pass_requests_for_verified_artifacts": sum(
            r["expected_two_pass_requests"] for r in proved
        ),
        "verified_actor_slots": sum(r["faces"] for r in proved),
        "verified_actors_with_actions": sum(
            r["faces"] - r["unclear_faces"] for r in proved
        ),
        "verified_actors_abstaining": sum(r["unclear_faces"] for r in proved),
        "work_mix_verified_actor_counts": dict(Counter(r["faces"] for r in proved)),
        "verification_failures": dict(
            Counter(r["failure"] for r in rows if "failure" in r)
        ),
        "error_reasons": dict(
            Counter(r["reason"] for r in rows if r["status"] in {"error", "deferred"})
        ),
        "terminal_p95_s": sorted(valid_times)[math.ceil(0.95 * len(valid_times)) - 1]
        if valid_times
        else None,
        "verified_photos_in_full_60s_blocks": minute_bins,
        "projected_queue_disposition_hours": remaining * seconds / len(done) / 3600
        if done
        else None,
        "hypothetical_hours_for_same_number_of_positive_photos": remaining
        * seconds
        / len(positive)
        / 3600
        if positive
        else None,
        "semantic_quality_accuracy": None,
        "canonical_publication_count": None,
        "uncertainty": "Within-window full-minute counts and independent repeats quantify drift. Queue-disposition ETA assumes constant mix, throughput and no arrivals. Positive-output hours assume every remaining photo can yield an action; actual positive remainder is unknown.",
    }


def collect_peers(out, start, end, observer):
    """Replay the registry at <=10s intervals, without calling any model or worker."""
    spec = importlib.util.spec_from_file_location("group_peer_observer", observer)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    ticks = list(range(start // SECOND, end // SECOND, 10))
    ticks.append(end // SECOND)
    samples = []
    for stamp in ticks:
        try:
            samples.append(module.collect(stamp, Path.home() / "kubeconfig"))
        except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
            samples.append({"as_of_unix_s": stamp, "failed": type(exc).__name__})
    save(out / "peers.json", samples)
    counts = {
        b: sum(peer_available(s.get("workloads", {}), b) for s in samples)
        for b in BACKENDS
    }
    fresh = Counter(
        w for s in samples for w, v in s.get("workloads", {}).items() if v["fresh"]
    )
    return {
        "samples": len(samples),
        "gate_open_samples": counts,
        "fresh_samples": dict(fresh),
        "failed_samples": sum("failed" in s for s in samples),
        "sha256": fingerprint((out / "peers.json").read_bytes()),
    }


def review(
    root,
    folder,
    original_scope,
    history,
    destination=None,
    peer_observer=None,
    duration=300,
    offset=0,
    historical_end=None,
    warmup_start=None,
):
    os.umask(0o077)
    samples = [
        json.loads(line) for line in (folder / "samples.jsonl").read_text().splitlines()
    ]
    scope_bytes = original_scope.read_bytes()
    scope = json.loads(scope_bytes)
    primary = scope["jobs"]
    anchor = samples[0]["observed_ns"]
    require(duration > 0 and offset >= 0 and history >= 0, "invalid window selection")
    t0 = anchor + offset * SECOND
    t1 = t0 + duration * SECOND
    out = folder
    if history or historical_end:
        require(not offset, "offset is for prospective windows")
        t1 = (
            historical_end
            if historical_end
            else anchor - (history - 1) * duration * SECOND
        )
        t0 = warmup_start if warmup_start is not None else t1 - duration * SECOND
        require(t0 < t1 <= time.time_ns(), "invalid historical interval")
        out = folder / f"historical-{t1}"
        history = True
    else:
        require(
            time.time_ns() >= t1 and samples[-1]["observed_ns"] >= t1 - SECOND // 2,
            "wait for closed measured window",
        )
        nearest_start = min(
            range(len(samples)), key=lambda i: abs(samples[i]["observed_ns"] - t0)
        )
        nearest_end = min(
            range(len(samples)), key=lambda i: abs(samples[i]["observed_ns"] - t1)
        )
        samples = samples[nearest_start : nearest_end + 1]
        captured_end = samples[-1]["observed_ns"]
        require(
            abs(samples[0]["observed_ns"] - t0) <= SECOND
            and abs(captured_end - t1) <= SECOND,
            "no observed boundary within one second",
        )
    if destination:
        out = destination
    if out != folder:
        out.mkdir(exist_ok=False)
    (out / "artifacts").mkdir(exist_ok=False)
    with closing(read_db(root / "group-queue.sqlite3")) as db:
        rows = db.execute(
            """SELECT asset,version,status,outcome,updated,attempts,priority FROM jobs
            WHERE updated>? AND updated<=? AND status NOT IN ('pending','running') ORDER BY updated""",
            (t0 / SECOND, t1 / SECOND),
        ).fetchall()
    if not history:
        # Events sampled on the boundary may be gone from the current SQLite row.
        captured = {
            tuple(row)
            for sample in samples
            for row in sample.get("recent", [])
            if t0 / SECOND < row[4] <= t1 / SECOND
        }
        rows = sorted(captured.union(rows), key=lambda row: (row[4], row[0]))
    events = []
    excluded = []
    for asset, version, state, value, updated, attempts, priority in rows:
        outside = t0 >= scope["observed_ns"] and primary.get(asset) != version
        outcome = json.loads(value or "{}")
        event = {
            "asset": asset,
            "version": version,
            "status": state,
            "backend": outcome.get("backend"),
            "attempts": attempts,
            "single_face_priority": priority,
            "updated": updated,
            "seconds": outcome.get("seconds"),
            "reason": outcome.get("reason"),
            "peer_wait_s": outcome.get("peer_wait_seconds"),
        }
        if state in {"complete", "withheld"}:
            try:
                event["readback"] = verify(
                    root, out, asset, version, outcome, state, t0, t1
                )
            except (
                OSError,
                ValueError,
                KeyError,
                TypeError,
                AttributeError,
                IndexError,
            ) as exc:
                event["failure"] = str(exc)[:160]
        if event.get("readback"):
            event["native_actor_slots"] = event["readback"]["faces"]
        else:
            try:
                key, boxes, _, _, _ = native_bindings(root, asset)
                if key == version:
                    event["native_actor_slots"] = len(boxes)
            except (OSError, ValueError, KeyError, TypeError):
                pass
        (excluded if outside else events).append(event)
    save(out / "outside-scope-events.json", excluded)
    save(out / "events.json", events)
    result = summarize(events, (t1 - t0) / SECOND, len(primary), t0)
    result.update(
        start_ns=t0,
        end_ns=t1,
        scope_sha256=fingerprint(scope_bytes),
        scope_observed_ns=scope["observed_ns"],
        verifier_sha256=QUALIFIER_SHA256,
        excluded_outside_original_scope=len(excluded),
        outside_scope_dispositions=dict(Counter(r["status"] for r in excluded)),
        outside_scope_reader_verified=dict(
            Counter(
                r["backend"]
                for r in excluded
                if r["status"] == "complete" and r.get("readback")
            )
        ),
        historically_reconstructed=bool(history),
        profile=PROFILE,
        events_sha256=fingerprint((out / "events.json").read_bytes()),
    )
    if warmup_start is not None:
        result["phase"] = "warmup_and_drain"
        result["reader_verified_photos_per_minute"] = None
        result["projected_queue_disposition_hours"] = None
        result["hypothetical_hours_for_same_number_of_positive_photos"] = None
    if not history:
        result["participant_sample_end_minus_window_end_s"] = (
            captured_end - t1
        ) / SECOND
        result["sample_count"] = len(samples)
        result["maximum_sample_gap_s"] = max(
            (b["observed_ns"] - a["observed_ns"]) / SECOND
            for a, b in itertools.pairwise(samples)
        )
        start, end = samples[0], samples[-1]
        result["participant_delta"] = {
            key: end["participant"].get(key, 0) - start["participant"].get(key, 0)
            for key in (
                "photos_scanned",
                "decisions",
                "failed_photos",
                "linked_mentions",
                "unresolved_mentions",
                "vision_calls",
                "verified_secondary_actions",
            )
        }
        result["participant_same_run"] = (
            end["participant"]["started"] == start["participant"]["started"]
        )
        result["lane_mix_samples"] = dict(
            Counter(json.dumps(s["running"], sort_keys=True) for s in samples)
        )
    if peer_observer:
        result["peer_activity"] = collect_peers(out, t0, t1, peer_observer)
    save(out / "review.json", result)
    print(json.dumps(result, sort_keys=True))


def combine(folders, original_scope, destination):
    """Combine consecutive 5-minute windows without counting a logical source twice."""
    os.umask(0o077)
    scope_bytes = original_scope.read_bytes()
    scope = json.loads(scope_bytes)
    all_events, slices, refs = [], [], []
    for folder in folders:
        raw = (folder / "review.json").read_bytes()
        value = json.loads(raw)
        require(
            value["scope_sha256"] == fingerprint(scope_bytes)
            and value["profile"] == PROFILE
            and not value["historically_reconstructed"],
            "incompatible frozen scope, profile or window origin",
        )
        require(
            value["duration_s"] == 300 and value["maximum_sample_gap_s"] <= 15,
            "incomplete five-minute window",
        )
        if slices:
            require(
                value["start_ns"] == slices[-1]["end_ns"],
                "windows overlap or have a gap",
            )
        events = (folder / "events.json").read_bytes()
        require(
            fingerprint(events) == value["events_sha256"], "stored evidence changed"
        )
        all_events.extend(json.loads(events))
        refs.append(
            {"review_sha256": fingerprint(raw), "events_sha256": value["events_sha256"]}
        )
        slices.append(value)
    start, end = slices[0]["start_ns"], slices[-1]["end_ns"]
    result = summarize(all_events, (end - start) / SECOND, len(scope["jobs"]), start)
    participant = Counter()
    for item in slices:
        participant.update(item["participant_delta"])
    result.update(
        start_ns=start,
        end_ns=end,
        scope_observed_ns=scope["observed_ns"],
        scope_sha256=fingerprint(scope_bytes),
        profile=PROFILE,
        verifier_sha256=QUALIFIER_SHA256,
        components=refs,
        participant_delta=dict(participant),
        observed_window_rates=[v["reader_verified_photos_per_minute"] for v in slices],
        within_window_sample_size_floor_met=all(
            sum(v["reader_verified_new_useful_photos"].values()) >= 10 for v in slices
        ),
        combined_sample_size_floor_met=sum(
            result["reader_verified_new_useful_photos"].values()
        )
        >= 10,
        excluded_outside_original_scope=sum(
            v["excluded_outside_original_scope"] for v in slices
        ),
    )
    hours = result["projected_queue_disposition_hours"]
    result["fixed_scope_projected_drain_at_unix_s"] = (
        scope["observed_ns"] / SECOND + hours * 3600 if hours else None
    )
    destination.mkdir(exist_ok=False)
    save(destination / "review.json", result)
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument(
        "--scope",
        type=Path,
        help="Opening asset/version scope; reuse the same file for all arms",
    )
    p.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    p.add_argument(
        "--historical-bucket",
        type=int,
        default=0,
        help="1 = 300 seconds preceding the opening sample; reconstruct only",
    )
    p.add_argument(
        "--output", type=Path, help="Fresh output folder for an independent readback"
    )
    p.add_argument(
        "--peer-observer",
        type=Path,
        help="Use the shared read-only Prometheus observer",
    )
    p.add_argument("--duration", type=int, default=300)
    p.add_argument(
        "--offset",
        type=int,
        default=0,
        help="Prospective window offset from first sample in seconds",
    )
    p.add_argument(
        "--historical-end-ns",
        type=int,
        help="Reconstruct closed jobs ending at this exact cutoff",
    )
    p.add_argument(
        "--warmup-start-ns",
        type=int,
        help="With historical end, isolate warm-up and suppress throughput/ETA",
    )
    p.add_argument(
        "--combine",
        type=Path,
        nargs="+",
        help="Subsequent consecutive window folders; first window is the positional folder",
    )
    a = p.parse_args()
    if a.combine:
        if not a.scope or not a.output:
            p.error("combining needs the original --scope and a fresh --output")
        combine([a.folder, *a.combine], a.scope, a.output)
        raise SystemExit(0)
    if a.warmup_start_ns and not a.historical_end_ns:
        p.error("warmup needs an exact end")
    review(
        a.root,
        a.folder,
        a.scope or a.folder / "scope.json",
        a.historical_bucket,
        a.output,
        a.peer_observer,
        a.duration,
        a.offset,
        a.historical_end_ns,
        a.warmup_start_ns,
    )
