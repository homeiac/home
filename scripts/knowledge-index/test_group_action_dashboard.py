"""Exercise the receipt-to-Grafana boundary with small synthetic closed windows."""

import contextlib
import hashlib
import importlib
import io
import json
import runpy
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

report = importlib.import_module("gen-group-action-dashboard")


def details(board):
    return next(panel["panels"] for panel in board["panels"] if panel.get("collapsed"))


class GroupActionDashboardTest(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.TemporaryDirectory()
        self.addCleanup(self.root.cleanup)
        self.path = Path(self.root.name) / "review.json"
        self.data = {
            "start_ns": 1_000_000_000,
            "end_ns": 61_000_000_000,
            "duration_s": 60.0,
            "new_complete_checkpoints": {"mac-metal": 3, "rtx3070": 2},
            "reader_verified_new_useful_photos": {"mac-metal": 1, "rtx3070": 2},
            "states": {"complete": 5, "withheld": 1, "deferred": 1},
            "fixed_remaining_photos": 36,
            "projected_queue_disposition_hours": 0.1,
            "scope_sha256": "a" * 64,
            "verified_actions": 4,
            "verified_actors_with_actions": 3,
            "verified_actors_abstaining": 2,
            "verification_failures": {"stale": 2},
            "historically_reconstructed": False,
            "terminal_p95_s": 30,
            "backend_details": {
                "mac-metal": {"seconds_p95": 30},
                "rtx3070": {"seconds_p95": 17},
            },
        }

    def load(self, label="Before"):
        self.path.write_text(json.dumps(self.data))
        return report.window(label, self.path)

    def test_chart_uses_unique_reader_results_and_distinct_terminal_projection(self):
        dashboard = report.dashboard(
            [self.load()], self.data["start_ns"], "Reference window"
        )
        chart = next(p for p in details(dashboard) if p["id"] == 32)
        self.assertEqual(
            [q["expr"] for q in chart["targets"]],
            ["vector(1 * 60 / 60.0)", "vector(2 * 60 / 60.0)", "vector(3 * 60 / 60.0)"],
        )
        self.assertIn(
            "| 5 (3 / 2) | 3 (1 / 2) | 6 | 6.00 | Unmeasured | 0.1 h · 1970-01-01 00:06:01 UTC |",
            next(p for p in details(dashboard) if p["id"] == 33)["options"]["content"],
        )

    def test_zero_progress_does_not_get_a_finish_time(self):
        self.data.update(states={"deferred": 2}, projected_queue_disposition_hours=None)
        for key in ["new_complete_checkpoints", "reader_verified_new_useful_photos"]:
            self.data[key] = {"mac-metal": 0, "rtx3070": 0}
        board = report.dashboard([self.load()], 1, "Held")
        row = next(p for p in details(board) if p["id"] == 33)["options"]["content"]
        self.assertEqual(
            next(p for p in board["panels"] if p["id"] == 3)["targets"], []
        )
        self.assertIn("Unmeasured | Unmeasured", row)

    def test_overview_matches_photo_layout_and_excludes_diagnostic_arms(self):
        board = report.dashboard(
            [self.load("Before"), self.load("Stopped control"), self.load("After")],
            1,
            "Held",
            comparison_labels=["Before", "After"],
        )
        panels = board["panels"]
        self.assertEqual(
            [p["type"] for p in panels[:11]],
            ["row"] + ["stat"] * 6 + ["timeseries"] * 2 + ["bargauge"] * 2,
        )
        self.assertEqual(
            [p["gridPos"]["x"] for p in panels[1:11]],
            [0, 4, 8, 12, 16, 20, 0, 12, 0, 12],
        )
        self.assertEqual([p["gridPos"]["w"] for p in panels[1:11]], [4] * 6 + [12] * 4)
        for p in panels[7:9]:
            self.assertTrue(p["targets"][0]["range"])
            self.assertIn("backend", p["targets"][0]["expr"])
        for p in panels[9:11]:
            self.assertEqual(
                [q["legendFormat"] for q in p["targets"]], ["Before", "After"]
            )
        self.assertFalse(any(p["type"] == "text" for p in panels))
        all_ids = [p["id"] for p in panels + details(board)]
        self.assertEqual(len(all_ids), len(set(all_ids)))
        self.assertNotIn("$photo_stage", json.dumps(panels))
        with self.assertRaisesRegex(ValueError, "Comparison labels"):
            report.dashboard([self.load()], 1, "", comparison_labels=["Missing"])

    def test_inconsistent_evidence_is_rejected(self):
        for key, value in [
            ("duration_s", 59),
            ("new_complete_checkpoints", {"mac-metal": 3}),
            ("reader_verified_new_useful_photos", {"mac-metal": 4, "rtx3070": 2}),
            ("states", {"complete": 4}),
            ("projected_queue_disposition_hours", 0.2),
        ]:
            previous = self.data[key]
            self.data[key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.load()
            self.data[key] = previous

    def test_cli_binds_private_scope_and_exports_aggregate_evidence_only(self):
        scope = Path(self.root.name) / "scope.json"
        scope.write_text(
            json.dumps(
                {"jobs": {f"private-{i}": "a" for i in range(36)}, "observed_ns": 10**9}
            )
        )
        self.data["lane_mix_samples"] = {'{"mac-metal": 1}': 6, "{}": 1}
        self.data["scope_sha256"] = hashlib.sha256(scope.read_bytes()).hexdigest()
        self.load()
        argv = [
            "report",
            "--window",
            "Before",
            str(self.path),
            "--scope",
            str(scope),
            "--decision",
            "Retain current settings",
            "--component",
            str(self.path),
        ]
        with (
            patch.object(sys, "argv", argv),
            contextlib.redirect_stdout(io.StringIO()) as collected,
        ):
            runpy.run_path(report.__file__, run_name="__main__")
        self.assertNotIn("private-", collected.getvalue())
        self.assertIn("1 / 0 × 6", collected.getvalue())
        self.data["scope_sha256"] = "x"
        self.load()
        with (
            patch.object(sys, "argv", argv),
            self.assertRaisesRegex(ValueError, "supplied backlog"),
        ):
            report.main()

    def test_empty_duplicate_labels_and_negative_counts(self):
        with self.assertRaisesRegex(ValueError, "distinct"):
            report.dashboard([], 1, "")
        before = self.load()
        with self.assertRaisesRegex(ValueError, "distinct"):
            report.dashboard([before, before], 1, "")
        self.data["reader_verified_new_useful_photos"]["mac-metal"] = -1
        with self.assertRaisesRegex(ValueError, "nonnegative"):
            self.load()

    def test_group_projection_uses_multi_face_terminal_rate_and_matching_scope(self):
        mix = {
            "native_face_counts": {"1": 24, "2": 12},
            "unknown_or_changed": 0,
            "scope_sha256": "a" * 64,
            "same_version_photos": 36,
        }
        self.data["by_native_face_count"] = {
            "1": {"states": {"complete": 3}},
            "2-4": {"states": {"complete": 2, "withheld": 1}, "verified_photos": 2},
        }
        board = report.dashboard([self.load()], 10**9, "Hold", work_mix=mix)
        row = next(p for p in details(board) if p["id"] == 33)["options"]["content"]
        self.assertIn("1970-01-01 00:04:01 UTC", row)
        self.assertIn("1970-01-01 00:06:01 UTC", row)
        sensitivity = next(p for p in details(board) if p["id"] == 34)["options"][
            "content"
        ]
        self.assertIn("1970-01-01 00:12:01 UTC", sensitivity)
        self.assertIn("1970-01-01 00:06:01 UTC", sensitivity)
        self.assertIn("24 single-face photos", row)
        with self.assertRaisesRegex(ValueError, "same source versions"):
            report.dashboard(
                [self.load()], 1, "Hold", work_mix={**mix, "unknown_or_changed": 1}
            )
        # A measurement with no multi-face terminals cannot project the priority queue.
        self.data["by_native_face_count"]["2-4"]["states"] = {}
        single_only = report.dashboard([self.load()], 10**9, "Hold", work_mix=mix)
        row = next(p for p in details(single_only) if p["id"] == 33)["options"][
            "content"
        ]
        self.assertIn("Unmeasured | 0.1 h", row)
        self.data["by_native_face_count"]["2-4"]["states"]["complete"] = 7
        with self.assertRaisesRegex(ValueError, "exceeds"):
            report.dashboard([self.load()], 1, "Hold", work_mix=mix)

    def test_warmup_stop_has_no_throughput_or_eta(self):
        stop = Path(self.root.name) / "stop.json"
        stop.write_text(json.dumps({"full_window_closed": False}))
        rows = [("3 Mac / 3 RTX", "Camera frame skips", stop)]
        dashboard = report.dashboard([self.load()], 1, "Held", rows)
        self.assertEqual(
            len(next(p for p in details(dashboard) if p["id"] == 32)["targets"]), 3
        )
        self.assertIn(
            "Camera frame skips",
            next(
                p
                for p in details(dashboard)
                if p["title"] == "Configurations stopped during warm-up"
            )["options"]["content"],
        )
        stop.write_text("{}")
        with self.assertRaisesRegex(ValueError, "unclosed measurement window"):
            report.dashboard([self.load()], 1, "Held", rows)

    def test_combined_window_uses_only_its_pinned_component_occupancies(self):
        self.data["components"] = [{"review_sha256": "aaa"}]
        w = self.load()
        with self.assertRaisesRegex(ValueError, "hashed component"):
            report.dashboard([w], 1, "Hold")
        board = report.dashboard(
            [w],
            1,
            "Hold",
            components={
                "aaa": {
                    "lane_mix_samples": {'{"mac-metal":1}': 5, '{"mac-metal":3}': 26}
                }
            },
        )
        costs = next(p for p in details(board) if p["id"] == 5)["options"]["content"]
        self.assertIn("W1: 1 / 0 × 5, 3 / 0 × 26", costs)

    def test_different_fixed_cohorts_cannot_be_compared(self):
        before = self.load()
        self.data["scope_sha256"] = "b" * 64
        with self.assertRaisesRegex(ValueError, "same frozen remainder"):
            report.dashboard([before, self.load("After")], 1, "Held")


if __name__ == "__main__":
    unittest.main()
