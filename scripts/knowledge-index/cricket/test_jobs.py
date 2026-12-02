"""Lease ownership, restart recovery, and cached window checkpoints."""

import base64
import io
import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from cricket.evidence import VERSION, audio_evidence, fingerprint
from cricket.jobs import claim, failed, heartbeat
from cricket.ledger import Conflict, Ledger
from cricket.prepare import prepare, save_private
from cricket.reconcile import reconcile
from cricket.test_reconcile import observation
from cricket.trial import interpret
from cricket.worker import export, policy, process


class JobTests(unittest.TestCase):
    def test_changed_rule_preserves_two_window_model_subject_and_anchor(self) -> None:
        for missing_second in (False, True):
            with (
                self.subTest(missing_second=missing_second),
                tempfile.TemporaryDirectory() as folder,
            ):
                root = Path(folder)
                ledger = Ledger(root / "ledger")
                ledger.add_album("o", "a", "original")
                ledger.add_asset("o", "a", "v", "video", 60, "v1")
                with ledger.connect(True) as db:
                    db.execute(
                        "INSERT INTO jobs(owner,asset,version,stage) VALUES('o','v','v1','analyze')"
                    )
                image = io.BytesIO()
                Image.new("RGB", (80, 80), "red").save(image, "JPEG")
                frame = base64.b64encode(image.getvalue()).decode()
                windows = [
                    {
                        "start": at,
                        "end": at + 30,
                        "positions": [at + 10],
                        "frames": [frame],
                        "audio": {"state": "unavailable", "segments": []},
                    }
                    for at in (0, 20)
                ]
                save_private(
                    root / "evidence/v.json",
                    {"asset": "v", "cache_key": "frozen", "windows": windows},
                )
                job = claim(ledger, "o", "a", "v1", root / "evidence", 100)
                album = {"id": "a", "default_batter": "original", "rule_revision": 1}
                args = (
                    ledger,
                    album,
                    job,
                    {"model": "fixture", "api": "openai"},
                    root / "evidence",
                    root,
                    None,
                )

                def answer(
                    row: dict, backend: dict, person: str, portrait: object
                ) -> dict:
                    second = row["window"]["start"] == 20
                    if second:
                        self.assertEqual(
                            row["window"]["track_anchor"]["person"], "original"
                        )
                    self.assertEqual(person, "original")
                    raw = json.dumps(
                        {
                            "events": [
                                {
                                    "role": "batting",
                                    "featured_batter": True,
                                    "track_match": second,
                                    "scene_continuity": "same_scene",
                                    "subject_location": {
                                        "frame_index": 0,
                                        "person_box": [0.1, 0.1, 0.5, 0.7],
                                        "face_box": None,
                                    },
                                }
                            ]
                        }
                    )
                    return interpret(raw, row, person, reference=False)

                with (
                    patch("cricket.worker.analyze_one", side_effect=answer),
                    patch(
                        "cricket.worker.heartbeat",
                        side_effect=[None, ValueError("retry")],
                    ),
                    self.assertRaises(ValueError),
                ):
                    process(*args)
                if missing_second:
                    next((root / "answers").rglob("1.json")).unlink()
                album.update(default_batter="new-rule-person", rule_revision=2)
                with patch(
                    "cricket.worker.analyze_one",
                    side_effect=answer
                    if missing_second
                    else AssertionError("no new inference"),
                ) as infer:
                    process(*args)
                self.assertEqual(infer.call_count, int(missing_second))
                outputs = [
                    json.loads(p.read_text())
                    for p in (root / "interpretations").rglob("*.json")
                ]
                self.assertEqual(len(outputs), 2)
                self.assertTrue(all(r["model_subject"] == "original" for r in outputs))
                self.assertTrue(
                    all(
                        r["proposals"][0]["data"]["actor"] == "new-rule-person"
                        for r in outputs
                    )
                )

    def test_legacy_raw_response_reinterprets_without_model_and_keeps_original(
        self,
    ) -> None:
        audio = {
            "audio_state": "speech",
            "transcript": '[{"start":20,"end":21,"text":"six"}]',
        }
        with self.ledger.connect() as db:
            asset = dict(db.execute("SELECT * FROM assets WHERE id='v'").fetchone())
        key = fingerprint({"asset": asset, "audio": audio})
        window = {
            "start": 0,
            "end": 30,
            "positions": [10],
            "frames": [base64.b64encode(b"fixture-jpeg").decode()],
            "audio": audio_evidence(audio, 0, 30),
            "context_summary": "",
        }
        save_private(
            self.root / "evidence/v.json",
            {"asset": "v", "version": VERSION, "cache_key": key, "windows": [window]},
        )
        raw = json.dumps({"events": [{"role": "batting", "featured_batter": True}]})
        job = self.claim()
        args = (
            self.ledger,
            {"id": "a", "default_batter": "person-a"},
            job,
            {"model": "fixture", "api": "openai"},
            self.root / "evidence",
            self.root,
            None,
        )
        with (
            patch(
                "cricket.worker.analyze_one",
                return_value={"raw": raw, "proposals": [observation()]},
            ),
            patch("cricket.worker.heartbeat", side_effect=ValueError("retry")),
            self.assertRaises(ValueError),
        ):
            process(*args)
        saved = next((self.root / "answers").rglob("0.json"))
        old = json.loads(saved.read_text())
        old.pop("interpretation_version")
        old.pop("interpretation_scope")
        save_private(saved, old)
        original = saved.read_bytes()
        with patch(
            "cricket.prepare.subprocess.run", side_effect=AssertionError("no decode")
        ):
            prepare(asset, host="unused", folder=self.root / "evidence", audio=audio)
        self.assertEqual(
            json.loads((self.root / "evidence/v.json").read_text())["cache_key"], key
        )
        with patch(
            "cricket.worker.analyze_one", side_effect=AssertionError("no inference")
        ) as infer:
            process(*args)
        self.assertEqual(infer.call_count, 0)
        self.assertEqual(saved.read_bytes(), original)
        replay = json.loads(
            next((self.root / "interpretations").rglob("0.json")).read_text()
        )
        self.assertTrue(replay["model_response_reused"])
        reaction = next(p for p in replay["proposals"] if p["data"]["outcome"] == "six")
        self.assertIsNone(reaction["data"]["actor"])

    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.ledger = Ledger(self.root / "ledger")
        self.ledger.add_album("o", "a", "person-a")
        self.ledger.add_asset("o", "a", "v", "video", 120, "v1")
        with self.ledger.connect(True) as db:
            db.execute(
                "INSERT INTO jobs(owner,asset,version,stage) VALUES('o','v','v1','analyze')"
            )
        save_private(
            self.root / "evidence/v.json",
            {"asset": "v", "cache_key": "source-v1", "windows": [{}, {}]},
        )

    def claim(self, now: float = 100) -> dict | None:
        return claim(self.ledger, "o", "a", "v1", self.root / "evidence", now)

    def test_pilot_scope_leaves_other_work_queued(self) -> None:
        self.assertIsNone(
            claim(
                self.ledger, "o", "a", "v1", self.root / "evidence", 100, allowed=set()
            )
        )
        with self.ledger.connect() as db:
            self.assertEqual(
                db.execute("SELECT state FROM jobs").fetchone()[0], "queued"
            )
        self.assertEqual(
            claim(
                self.ledger, "o", "a", "v1", self.root / "evidence", 100, allowed={"v"}
            )["asset"],
            "v",
        )

    def test_only_one_dispatcher_can_claim_a_job_and_stale_workers_are_fenced(
        self,
    ) -> None:
        with ThreadPoolExecutor(2) as pool:
            jobs = list(pool.map(lambda _: self.claim(), range(2)))
        first = next(j for j in jobs if j is not None)
        self.assertEqual(sum(j is not None for j in jobs), 1)
        second = self.claim(1100)
        self.assertNotEqual(first["lease"], second["lease"])
        with self.assertRaises(Conflict):
            heartbeat(self.ledger, first, 1)
        with self.assertRaises(Conflict):
            reconcile(
                self.ledger,
                "o",
                "a",
                "v",
                "v1",
                [observation()],
                model="fixture",
                version="v1",
                run="r",
                lease=first["lease"],
            )
        self.assertEqual(self.ledger.list_events("o", "a"), [])

    def test_failed_assets_keep_checkpoints_and_stop_after_three_attempts(self) -> None:
        for n in range(3):
            job = self.claim(10**12 + n * 1000)
            heartbeat(self.ledger, job, 1)
            failed(self.ledger, job, "fixture failure")
        self.assertIsNone(self.claim(10**13))
        with self.ledger.connect() as db:
            row = db.execute("SELECT * FROM jobs").fetchone()
            self.assertEqual(row["state"], "error")
            self.assertEqual(row["attempts"], 3)
            self.assertEqual(json.loads(row["checkpoint"])["completed_windows"], 1)

    def test_successful_windows_survive_retry_and_completion_is_atomic(self) -> None:
        job = self.claim()
        backend = {"model": "fixture", "api": "openai"}
        with (
            patch(
                "cricket.worker.analyze_one",
                side_effect=[{"proposals": [observation()]}, ValueError("failure")],
            ),
            self.assertRaises(ValueError),
        ):
            process(
                self.ledger,
                {"id": "a", "default_batter": "person-a"},
                job,
                backend,
                self.root / "evidence",
                self.root,
                None,
            )
        with patch(
            "cricket.worker.analyze_one", return_value={"proposals": [observation(31)]}
        ) as infer:
            process(
                self.ledger,
                {"id": "a", "default_batter": "person-a"},
                job,
                backend,
                self.root / "evidence",
                self.root,
                None,
            )
            self.assertEqual(infer.call_count, 1)
        with self.ledger.connect() as db:
            self.assertEqual(
                db.execute("SELECT state FROM jobs").fetchone()[0], "complete"
            )
        self.assertEqual(len(self.ledger.list_events("o", "a")), 1)
        export(self.ledger, self.root / "effective")
        self.assertEqual(
            len(json.loads((self.root / "effective/a.json").read_text())["events"]), 1
        )

    def test_jobs_without_prepared_evidence_wait_and_policy_bounds_are_enforced(
        self,
    ) -> None:
        self.assertIsNone(claim(self.ledger, "o", "a", "v1", self.root / "absent", 100))
        path = self.root / "policy.json"
        value = {"enabled": True, "backends": {"mac": {"workers": 4, "max_workers": 4}}}
        save_private(path, value)
        self.assertEqual(policy(path), value)
        for bad in (
            {"enabled": 1, "backends": {}},
            {"enabled": True, "backends": []},
            {"enabled": True, "backends": {"mac": {"workers": 5, "max_workers": 4}}},
        ):
            save_private(path, bad)
            with self.assertRaises(ValueError):
                policy(path)


if __name__ == "__main__":
    unittest.main()
