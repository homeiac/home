"""Bounded, offline evidence-reuse pilot; never decode, infer, or modify source state."""

import argparse
import hashlib
import json
import logging
import sqlite3
import time
from pathlib import Path
from unittest.mock import patch

from .prepare import prepare, save_private


def digest(path: Path) -> str:
    """Hash a saved input without exposing private contents."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def pixel_digest(value: dict) -> str:
    """Bind ordered frames and exact saved sample positions independently of text."""
    return hashlib.sha256(
        json.dumps(
            [
                {k: w[k] for k in ("start", "end", "positions", "frames")}
                for w in value["windows"]
            ],
            sort_keys=True,
        ).encode()
    ).hexdigest()


def run(ledger: Path, evidence: Path, runtime: Path, output: Path) -> dict:
    """Replay fourteen duration-stratified videos and two photos in a fresh directory."""
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    with sqlite3.connect(ledger.resolve().as_uri() + "?mode=ro", uri=True) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA query_only=ON")
        assets = [
            dict(r) for r in db.execute("SELECT * FROM assets ORDER BY duration,id")
        ]
    videos = [a for a in assets if a["kind"] == "video"]
    count = min(14, len(videos))
    selected = [
        videos[round(i * (len(videos) - 1) / max(1, count - 1))] for i in range(count)
    ]
    selected += [a for a in assets if a["kind"] == "photo"][:2]
    audio = json.loads(runtime.read_text())["audio"]
    save_private(
        output / "inputs.json",
        {
            "mode": "offline_evaluation",
            "assets": selected,
            "ledger_sha256": digest(ledger),
            "runtime_sha256": digest(runtime),
            "evidence": {
                a["id"]: digest(evidence / (a["id"] + ".json")) for a in selected
            },
            "selection": "duration strata, not semantic ground truth or representative accuracy claim",
        },
    )
    copied = output / "evidence"
    copied.mkdir(mode=0o700)
    rows = []
    started = time.monotonic()
    for asset in selected:
        path = copied / (asset["id"] + ".json")
        original = json.loads((evidence / path.name).read_text())
        save_private(path, original)
        before = pixel_digest(original)
        row = {
            "asset": asset["id"],
            "kind": asset["kind"],
            "windows": len(original["windows"]),
        }
        try:
            with patch(
                "cricket.prepare.subprocess.run",
                side_effect=RuntimeError("legacy_provenance_unverified"),
            ):
                prepare(
                    asset, host="forbidden", folder=copied, audio=audio.get(asset["id"])
                )
                adopted = json.loads(path.read_text())
                changed = {
                    **(audio.get(asset["id"]) or {}),
                    "visual_summary": "Offline context-change probe",
                }
                prepare(asset, host="forbidden", folder=copied, audio=changed)
                updated = json.loads(path.read_text())
                prepare(asset, host="forbidden", folder=copied, audio=None)
                removed = json.loads(path.read_text())
            assert before == pixel_digest(updated) == pixel_digest(removed)
            assert adopted["cache_key"] != updated["cache_key"] != removed["cache_key"]
            assert all(
                w["audio"]["segments"] == [] and w["context_summary"] == ""
                for w in removed["windows"]
            )
            assert original.get("identity_context") == removed.get("identity_context")
            row["state"] = "reuse_and_invalidation_verified"
        except RuntimeError as error:
            if str(error) != "legacy_provenance_unverified":
                raise
            row["state"] = "legacy_provenance_unverified"
        rows.append(row)
    save_private(output / "cases.json", {"cases": rows})
    summary = {
        "mode": "offline_evaluation",
        "sources": len(rows),
        "videos": sum(r["kind"] == "video" for r in rows),
        "photos": sum(r["kind"] == "photo" for r in rows),
        "verified_reuse": sum(
            r["state"] == "reuse_and_invalidation_verified" for r in rows
        ),
        "unverified_legacy": sum(
            r["state"] == "legacy_provenance_unverified" for r in rows
        ),
        "elapsed_seconds": round(time.monotonic() - started, 3),
        "decode_calls": 0,
        "model_calls": 0,
        "new_production_completions": 0,
        "accepted_moments": None,
        "missed_moments": None,
        "wrong_attribution": None,
        "usable_bounds": None,
        "review_seconds": None,
    }
    save_private(output / "summary.json", summary)
    return summary


def main() -> None:
    """Keep identifiers and pixel data private; print only aggregate pilot results."""
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("ledger", "evidence", "runtime", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    logging.getLogger(__name__).info(
        "%s", json.dumps(run(**vars(args)), sort_keys=True)
    )


if __name__ == "__main__":
    main()
