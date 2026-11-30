"""Regressions for scoped production-output accounting and reader proof."""

import hashlib
import io
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from group_activity import PROFILE
from openlabel_album import stable_id
from qualify_group_window import (
    combine,
    review,
    service_cost,
    summarize,
    verify_projection,
)


class GroupWindowTest(unittest.TestCase):
    def test_deferred_latency_cannot_change_terminal_latency_or_progress(self):
        rows = [
            {
                "asset": "a",
                "version": "v",
                "status": "complete",
                "backend": "mac-metal",
                "seconds": 20,
                "updated": 1.1,
                "readback": {
                    "faces": 3,
                    "actions": 1,
                    "unclear_faces": 2,
                    "expected_two_pass_requests": 2,
                },
            },
            {
                "asset": "b",
                "version": "v",
                "status": "deferred",
                "backend": "mac-metal",
                "seconds": 1000,
                "reason": "timeout",
                "updated": 1.2,
            },
            {
                "asset": "c",
                "version": "v",
                "status": "withheld",
                "backend": "rtx3070",
                "seconds": 10,
                "updated": 1.3,
                "readback": {
                    "faces": 2,
                    "actions": 0,
                    "unclear_faces": 2,
                    "expected_two_pass_requests": 2,
                },
            },
        ]
        report = summarize(rows, 300, 600, 0)
        self.assertEqual(
            summarize(rows, 59, 600, 0)["verified_photos_in_full_60s_blocks"], []
        )
        self.assertEqual(report["terminal_p95_s"], 20)
        self.assertEqual(
            report["reader_verified_new_useful_photos"], {"mac-metal": 1, "rtx3070": 0}
        )
        self.assertEqual(report["verified_actors_abstaining"], 4)
        self.assertEqual(report["projected_queue_disposition_hours"], 25)
        self.assertEqual(
            report["hypothetical_hours_for_same_number_of_positive_photos"], 50
        )
        with self.assertRaisesRegex(ValueError, "multiple terminal"):
            summarize(rows + rows[:1], 300, 600, 0)

    def test_reader_swapped_directed_target_is_rejected(self):
        boxes = {"a": [0, 0, 0.2, 0.2], "b": [0.4, 0.4, 0.6, 0.6]}
        card = {
            "asset": "photo",
            "width": 100,
            "height": 100,
            "faces": {
                "u": {
                    "face_namespace": "immich",
                    "face_id": "a",
                    "box": [10, 10, 20, 20],
                },
                "v": {
                    "face_namespace": "immich",
                    "face_id": "b",
                    "box": [50, 50, 20, 20],
                },
            },
        }
        span = {
            "id": stable_id("photo", PROFILE, "a", "looking"),
            "verb": "looks",
            "code": "ACT.008",
            "roles": {"actor": "u"},
            "participants": [{"role": "at", "face": "v"}],
        }
        card["group_activity"] = {
            "observations": [
                {"subject": "u", "spans": [span]},
                {"subject": "v", "spans": []},
            ]
        }
        saved = {
            "people": {
                "a": [
                    {
                        "code": "ACT.008",
                        "action": "looking",
                        "targets": [{"preposition": "at", "face": "b"}],
                    }
                ],
                "b": [],
            }
        }
        card["group_activity"]["sentences"] = [{"spans": [span]}]
        self.assertTrue(verify_projection(card, saved, boxes, {}))
        with self.assertRaisesRegex(ValueError, "current person assignment"):
            verify_projection(
                card,
                saved,
                boxes,
                {},
                {"a": ("different", "different"), "b": (None, None)},
            )
        card["group_activity"]["sentences"].clear()
        with self.assertRaisesRegex(ValueError, "group predicate"):
            verify_projection(card, saved, boxes, {})
        card["group_activity"]["sentences"] = [{"spans": [span]}]
        span["participants"][0]["face"] = "u"
        with self.assertRaisesRegex(ValueError, "directed participants"):
            verify_projection(card, saved, boxes, {})
        span["participants"][0]["face"] = "v"
        card["group_activity"]["observations"].pop()
        with self.assertRaisesRegex(ValueError, "native actor roster"):
            verify_projection(card, saved, boxes, {})

    def test_cost_separates_wire_time_and_rejects_missing_calls(self):
        timing = {
            "thumbnail_read_seconds": 0.1,
            "decode_resize_seconds": 0.2,
            "model_request_seconds": [8.0, 9.0],
        }
        row = {
            "seconds": 20,
            "backend": "rtx3070",
            "peer_wait_s": 1.4,
            "readback": {"expected_two_pass_requests": 2, "worker_timing": timing},
        }
        self.assertEqual(service_cost([row])["rtx3070"]["model_client_share"], 0.85)
        timing["model_request_seconds"].pop()
        with self.assertRaisesRegex(ValueError, "request count"):
            service_cost([row])

    def test_warmup_retains_out_of_scope_outcomes_without_projecting_eta(self):
        with tempfile.TemporaryDirectory() as directory:
            d = Path(directory)
            (d / "scope.json").write_text(
                json.dumps({"observed_ns": 1, "jobs": {"inside": "v"}})
            )
            (d / "samples.jsonl").write_text(json.dumps({"observed_ns": 1}))
            with closing(sqlite3.connect(d / "group-queue.sqlite3")) as db, db:
                db.execute(
                    "CREATE TABLE jobs(asset,version,status,outcome,updated,attempts,priority)"
                )
                payload = json.dumps(
                    {"backend": "mac-metal", "seconds": 10, "reason": "invalid"}
                )
                db.executemany(
                    "INSERT INTO jobs VALUES(?,?,?,?,?,?,?)",
                    [
                        (asset, "v", "error", payload, 11.0, 1, 0)
                        for asset in ("inside", "outside")
                    ],
                )
            with (
                patch(
                    "qualify_group_window.native_bindings",
                    return_value=("v", {"f": []}, 0, {}, {}),
                ),
                redirect_stdout(io.StringIO()),
            ):
                review(
                    d,
                    d,
                    d / "scope.json",
                    0,
                    d / "result",
                    historical_end=12_000_000_000,
                    warmup_start=10_000_000_000,
                )
            result = json.loads((d / "result/review.json").read_text())
            self.assertEqual(result["states"], {"error": 1})
            self.assertEqual(result["outside_scope_dispositions"], {"error": 1})
            self.assertIsNone(result["projected_queue_disposition_hours"])
            self.assertIsNone(result["reader_verified_photos_per_minute"])

    def test_combined_windows_reject_gaps_and_changed_receipts(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            scope = root / "scope"
            scope.write_text(json.dumps({"observed_ns": 1, "jobs": {"x": "v"}}))
            folders = [root / "w1", root / "w2"]
            for index, folder in enumerate(folders):
                folder.mkdir()
                events = b"[]"
                (folder / "events.json").write_bytes(events)
                start = (index * 300 + 1) * 10**9
                data = {
                    "duration_s": 300,
                    "start_ns": start,
                    "end_ns": start + 300 * 10**9,
                    "scope_sha256": hashlib.sha256(scope.read_bytes()).hexdigest(),
                    "profile": PROFILE,
                    "maximum_sample_gap_s": 10,
                    "historically_reconstructed": False,
                    "events_sha256": hashlib.sha256(events).hexdigest(),
                    "participant_delta": {},
                    "reader_verified_photos_per_minute": 0,
                    "reader_verified_new_useful_photos": {},
                    "excluded_outside_original_scope": 0,
                }
                (folder / "review.json").write_text(json.dumps(data))
            with redirect_stdout(io.StringIO()):
                combine(folders, scope, root / "combined")
            summary = json.loads((root / "combined/review.json").read_text())
            self.assertEqual(summary["duration_s"], 600)
            self.assertFalse(summary["combined_sample_size_floor_met"])
            self.assertIsNone(summary["fixed_scope_projected_drain_at_unix_s"])
            with self.assertRaisesRegex(ValueError, "gap"):
                combine(folders[::-1], scope, root / "out-of-order")
            (folders[0] / "events.json").write_text("[{}]")
            with self.assertRaisesRegex(ValueError, "changed"):
                combine(folders, scope, root / "tampered")


if __name__ == "__main__":
    unittest.main()
