"""Offline pilot denominators and rule replay never manufacture new inference."""

import base64
import json
from pathlib import Path

from cricket.discovery_replay import run
from cricket.evidence import VERSION, audio_evidence, fingerprint
from cricket.ledger import Ledger
from cricket.prepare import save_private
from cricket.trial import interpret


def test_small_cohort_counts_each_source_once(tmp_path: Path) -> None:
    ledger = Ledger(tmp_path / "ledger")
    ledger.add_album("o", "a", "person")
    for i in range(3):
        ledger.add_asset("o", "a", str(i), "video", 30 + i, "source")
    with ledger.connect() as db:
        assets = [dict(r) for r in db.execute("SELECT * FROM assets")]
    for asset in assets:
        save_private(
            tmp_path / "evidence" / (asset["id"] + ".json"),
            {
                "asset": asset["id"],
                "version": VERSION,
                "cache_key": fingerprint({"asset": asset, "audio": None}),
                "windows": [
                    {
                        "start": 0,
                        "end": asset["duration"],
                        "positions": [1],
                        "frames": [base64.b64encode(b"fixture").decode()],
                        "audio": audio_evidence(None, 0, asset["duration"]),
                        "context_summary": "",
                    }
                ],
            },
        )
    save_private(tmp_path / "runtime.json", {"audio": {}})
    result = run(
        ledger.path, tmp_path / "evidence", tmp_path / "runtime.json", tmp_path / "out"
    )
    cases = json.loads((tmp_path / "out/cases.json").read_text())["cases"]
    assert len({r["asset"] for r in cases}) == result["sources"] == 3
    assert result["verified_reuse"] == 3
    assert (
        result["model_calls"]
        == result["decode_calls"]
        == result["new_production_completions"]
        == 0
    )
    assert result["missed_moments"] is None


def test_rule_replay_changes_assumption_without_renaming_reference_subject() -> None:
    row = {
        "asset": {"kind": "video", "duration": 30},
        "window": {
            "start": 0,
            "end": 30,
            "audio": {"state": "unavailable", "segments": []},
        },
    }
    raw = json.dumps(
        {
            "events": [
                {"role": "batting", "featured_batter": True, "actor": "unknown"},
                {"role": "bowling", "actor": "adil"},
            ]
        }
    )
    result = interpret(
        raw, row, "new-batter", reference=True, model_subject="original-reference"
    )
    assert result["proposals"][0]["data"]["actor"] == "new-batter"
    assert result["proposals"][0]["evidence"]["identity_basis"] == "user_album_rule"
    assert result["proposals"][1]["data"]["actor"] == "original-reference"
    assert result["model_subject"] == "original-reference"
