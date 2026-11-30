"""Reconcile group activity from current face inventory, including legacy photos."""

import argparse
import fcntl
import json
import os
import sqlite3
import tempfile
import time
from contextlib import closing
from io import BytesIO
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen
from uuid import UUID

from PIL import Image, ImageOps

from action_evidence import ROUTE, plan_for_asset
from group_activity import PREPOSITIONS, PROFILE, observe_scene, source_key
from library_worker import observe

# Ollama accepts JSON Schema. Keep the same vocabulary, actor checks and two-pass
# agreement as the Mac client, while constraining spelling and field types.
ACTION_SCHEMA = {
    "type": "object",
    "required": ["people"],
    "properties": {
        "people": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["label", "actions"],
                "properties": {
                    "label": {"type": "integer", "minimum": 1},
                    "actions": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "required": ["action", "preposition", "target"],
                            "properties": {
                                "action": {
                                    "type": "string",
                                    "pattern": "^[a-z]{1,28}ing$",
                                },
                                "preposition": {
                                    "type": "string",
                                    "enum": ["", *PREPOSITIONS],
                                },
                                "target": {"type": "integer", "minimum": 0},
                            },
                        },
                    },
                },
            },
        }
    },
}


def eligible(reviewed):
    return (
        reviewed.get("media_type", "Photo") == "Photo"
        and reviewed.get("date_status") != "composite"
        and not any(
            face.get("depicted_in") for face in reviewed.get("faces", {}).values()
        )
    )


def current(root, asset):
    with closing(
        sqlite3.connect((root / "library.sqlite3").as_uri() + "?mode=ro", uri=True)
    ) as db:
        db.execute(
            "ATTACH DATABASE ? AS source",
            ((root / "reader-identity.sqlite3").as_uri() + "?mode=ro",),
        )
        db.execute("BEGIN")
        owner, library, stamp = db.execute(
            "SELECT owner,library,observed FROM source.metadata"
        ).fetchone()
        if (
            db.execute("SELECT owner,library FROM scope").fetchone() != (owner, library)
            or time.time() - stamp > 900
        ):
            raise ValueError("Identity inventory requires refresh")
        row = db.execute(
            """SELECT p.path,p.checksum,r.card FROM photos p JOIN source.photos s
            ON s.asset=p.id AND s.checksum=p.checksum LEFT JOIN reviewed r ON r.photo=p.id
            WHERE p.id=?""",
            (asset,),
        ).fetchone()
        boxes = {
            f: json.loads(b)
            for f, b in db.execute(
                "SELECT face,box FROM source.faces WHERE photo=?", (asset,)
            )
        }
        if not row or not boxes:
            return None
        reviewed = json.loads(row[2] or "{}")
        if not eligible(reviewed):
            return None
        return row[0], boxes, source_key(asset, row[1], boxes)


def process(
    root,
    asset,
    backend,
    endpoint,
    *,
    before_request=None,
    after_request=None,
    reuse_only=False,
):
    asset = str(UUID(asset))
    source = current(root, asset)
    if source is None:
        return "ineligible"
    path, boxes, key = source
    folder = root / "reader-group-activity"
    dest = folder / (asset + ".json")
    previous = json.loads(dest.read_bytes()) if dest.exists() else {}
    same_source = (
        previous.get("input_hash") == key
        and previous.get("profile") == PROFILE
        and set(previous.get("people", {})) == set(boxes)
    )
    plan = plan_for_asset(root, asset)
    if plan is None or plan["input_hash"] != key:
        return "source_changed"
    if (
        same_source
        and previous.get("source_stamp") is not None
        and previous["source_stamp"] != plan.get("source_stamp")
    ):
        same_source = False
    if (
        same_source
        and previous.get("route_profile") == ROUTE
        and previous.get("evidence_hash") == plan["evidence_hash"]
        and previous.get("dependency_marker") == plan.get("dependency_marker")
    ):
        return "reused"
    missing = plan["missing"]
    raw = {}
    prior_slots = previous.get("model_slots", {}) if same_source else {}
    legacy = (
        previous
        if same_source and "route_profile" not in previous
        else previous.get("legacy_raw")
        if same_source
        else None
    )
    prior_answers = previous.get("model_people", {}) if same_source else {}
    pending = {}
    for fid, slots in missing.items():
        if legacy is not None and "action" in slots and len(slots) == 1:
            # Historic full-label evaluation includes an explicit abstention.
            raw[fid] = legacy["people"][fid]
        elif fid in prior_answers and prior_slots.get(fid) == slots:
            raw[fid] = prior_answers[fid]
        else:
            pending[fid] = slots
    if reuse_only and pending:
        return "needs_model"
    timing = {
        "thumbnail_read_seconds": 0.0,
        "decode_resize_seconds": 0.0,
        "model_request_seconds": [],
    }

    def call(jpeg, prompt):
        if before_request is not None:
            before_request()
        start = time.monotonic()
        returned = False
        try:
            answer = observe(
                backend, endpoint, [jpeg], prompt, ACTION_SCHEMA, output_tokens=640
            )
            returned = True
            return answer
        finally:
            elapsed = time.monotonic() - start
            if after_request is not None:
                after_request(elapsed, returned)
            timing["model_request_seconds"].append(round(elapsed, 4))

    if pending:
        preview_start = time.monotonic()
        with urlopen(
            "https://photos.app.home.panderosystems.com/api/thumbnail?"
            + urlencode({"path": path}),
            timeout=30,
        ) as reply:
            image_bytes = reply.read(8_000_001)
        if len(image_bytes) > 8_000_000:
            raise ValueError("Oversize preview")
        decode_start = time.monotonic()
        with Image.open(BytesIO(image_bytes)) as original:
            image = ImageOps.exif_transpose(original).convert("RGB")
        image.thumbnail((1280, 1280))
        timing["thumbnail_read_seconds"] = round(decode_start - preview_start, 4)
        timing["decode_resize_seconds"] = round(time.monotonic() - decode_start, 4)
        raw.update(observe_scene(image, boxes, call, missing=pending))
    if current(root, asset) != source or plan_for_asset(root, asset) != plan:
        return "source_changed"
    accepted = {
        fid: [
            action
            for action in actions
            if not any(
                [action["action"], t["face"]] in plan.get("blocked", {}).get(fid, ())
                or t["face"] in plan["withheld"]
                for t in action["targets"]
            )
        ]
        for fid, actions in raw.items()
    }
    people = {fid: list(actions) for fid, actions in plan["people"].items()}
    for fid, actions in accepted.items():
        for action in actions:
            if action not in people[fid]:
                people[fid].append(action)
    unresolved = {}
    for fid, slots in missing.items():
        failed = [
            slot
            for slot in slots
            if (
                not accepted[fid]
                if slot == "action"
                else not any(
                    entry["action"] == slot and entry["targets"]
                    for entry in accepted[fid]
                )
            )
        ]
        if failed:
            unresolved[fid] = failed
    result = {
        "profile": PROFILE,
        "input_hash": key,
        "route_profile": ROUTE,
        "evidence_hash": plan["evidence_hash"],
        "dependency_marker": plan.get("dependency_marker"),
        "source_stamp": plan.get("source_stamp"),
        "people": people,
        "saved_claims": plan["claims"],
        "model_slots": missing,
        "model_people": raw,
        "unresolved": unresolved,
        "withheld": plan["withheld"],
        "backend": backend if pending else "saved-evidence",
        "scope": "source-bound saved facts plus two-order agreement on requested residuals",
        "observed": time.time(),
        "timing": timing,
    }
    if legacy is not None:
        result["legacy_raw"] = legacy
    folder.mkdir(mode=0o700, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", dir=folder, delete=False) as temp:
        json.dump(result, temp)
        temp.flush()
        os.fsync(temp.fileno())
    os.replace(temp.name, dest)
    return "saved"


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--asset", action="append")
    mode.add_argument("--all", action="store_true")
    p.add_argument("--limit", type=int)
    p.add_argument("--backend", choices=["mac-metal", "rtx3070"], default="mac-metal")
    p.add_argument("--endpoint", default="http://127.0.0.1:19476")
    args = p.parse_args()
    os.umask(0o077)
    with (args.root / "group-activity.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        assets = args.asset
        if args.all:
            with closing(
                sqlite3.connect(
                    (args.root / "reader-identity.sqlite3").as_uri() + "?mode=ro",
                    uri=True,
                )
            ) as db:
                assets = [
                    a
                    for (a,) in db.execute(
                        "SELECT DISTINCT photo FROM faces ORDER BY photo"
                    )
                ]
        counts = {}
        for asset in assets:
            state = process(args.root, asset, args.backend, args.endpoint)
            counts[state] = counts.get(state, 0) + 1
            if args.limit and counts.get("saved", 0) >= args.limit:
                break
        print(json.dumps(counts))
