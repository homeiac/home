"""A real queue database with synthetic photo IDs and a mocked inference boundary."""

import json
import sqlite3
import tempfile
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from io import BytesIO
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from PIL import Image

import group_activity_worker as worker
import group_queue as q


class QueueTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        with closing(sqlite3.connect(self.root / "library.sqlite3")) as db, db:
            db.executescript("""CREATE TABLE scope(owner,library);INSERT INTO scope VALUES(1,2);
                CREATE TABLE photos(id,path,checksum); CREATE TABLE reviewed(photo,card); CREATE TABLE jobs(status);
                INSERT INTO photos VALUES ('a','p','c'),('b','p','c'),('c','p','c'),('d','p','c');
                INSERT INTO reviewed VALUES ('d','{"media_type":"Collage"}');""")
        self.identity = self.root / "reader-identity.sqlite3"
        with closing(sqlite3.connect(self.identity)) as db, db:
            db.executescript("""CREATE TABLE metadata(owner,library,observed);CREATE TABLE photos(asset,checksum);
            CREATE TABLE faces(photo,face,box); INSERT INTO photos VALUES ('a','c'),('b','c'),('c','c'),('d','c');
            INSERT INTO faces VALUES ('a','1','[0,0,1,1]'),('b','2','[0,0,1,1]'),
            ('b','3','[0,0,1,1]'),('d','4','[0,0,1,1]');""")
            db.execute("INSERT INTO metadata VALUES(1,2,?)", (time.time(),))
        q.reconcile(self.root)

    def test_report_distinguishes_running_claims_from_completions(self):
        with closing(q.connect(self.root)) as db:
            q.take(db, "mac-metal")
        metrics = __import__("photo-stage-metrics")
        with patch.object(metrics, "publish_textfile") as publish:
            q.report(self.root, "metrics-host")
        body = publish.call_args.args[0]
        observed_line = next(
            line
            for line in body.splitlines()
            if line.startswith(
                "knowledge_index_photo_stage_backend_observed_timestamp_seconds{"
            )
        )
        self.assertLess(abs(time.time() - float(observed_line.split()[-1])), 5)
        for backend, count in (("mac-metal", 1), ("rtx3070", 0)):
            self.assertIn(
                f'knowledge_index_photo_stage_backend_running{{stage="{q.STAGE}",backend="{backend}"}} {count}\n',
                body,
            )
            self.assertIn(
                f'knowledge_index_photo_stage_backend_completed{{stage="{q.STAGE}",backend="{backend}"}} 0\n',
                body,
            )

    def test_unique_priority_restart_stale_geometry_scope(self):
        def take_one(_):
            with closing(q.connect(self.root)) as db:
                return q.take(db, "mac-metal")

        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(take_one, range(2)))
        self.assertEqual({r[0] for r in results}, {"a", "b"})
        self.assertIsNone(take_one(0))
        q.reconcile(self.root)
        first = take_one(0)
        self.assertEqual(first[0], "b")
        with closing(sqlite3.connect(self.identity)) as db, db:
            db.execute("UPDATE faces SET box='[0,0,0.5,0.5]' WHERE face='2'")
            db.execute("DELETE FROM photos WHERE asset='a'")
        q.reconcile(self.root)
        self.assertNotEqual(first[1], take_one(0)[1])
        self.assertEqual(q.status(self.root)["total"], 1)

    def test_periodic_reconcile_preserves_claims_until_changed_or_removed_sources_settle(
        self,
    ):
        with closing(q.connect(self.root)) as db:
            b, a = q.take(db, "mac-metal"), q.take(db, "rtx3070")
            claimed = db.execute("SELECT * FROM jobs ORDER BY asset").fetchall()
        with closing(sqlite3.connect(self.identity)) as src, src:
            src.execute("DELETE FROM photos WHERE asset='a'")
            src.execute("UPDATE faces SET box='[0,0,0.5,0.5]' WHERE face='2'")
            src.execute("INSERT INTO faces VALUES('c','5','[0,0,1,1]')")
        q.reconcile(self.root, recover_abandoned=False)
        with closing(q.connect(self.root)) as db, db:
            self.assertEqual(
                db.execute(
                    "SELECT * FROM jobs WHERE status='running' ORDER BY asset"
                ).fetchall(),
                claimed,
            )
            self.assertEqual(q.take(db, "rtx3070")[0], "c")
            self.assertIsNone(q.take(db, "mac-metal"))
            # Complete the old versions; retries that are not due stay deferred.
            db.execute(
                "UPDATE jobs SET status='deferred',attempts=1,updated=?", (time.time(),)
            )
        q.reconcile(self.root, recover_abandoned=False)
        with closing(q.connect(self.root)) as db, db:
            self.assertIsNone(
                db.execute("SELECT 1 FROM jobs WHERE asset=?", (a[0],)).fetchone()
            )
            self.assertNotEqual(b[1], q.take(db, "mac-metal")[1])
            self.assertIsNone(q.take(db, "rtx3070"))
            db.execute("UPDATE jobs SET updated=0 WHERE asset='c'")
        q.reconcile(self.root, recover_abandoned=False)
        with closing(q.connect(self.root)) as db:
            self.assertEqual(q.take(db, "rtx3070")[0], "c")

    def test_idle_lane_serves_new_epoch_without_restarting_slow_photo(self):
        slow_started, new_done = threading.Event(), threading.Event()
        seen = []

        def process(root, asset, backend, endpoint, before_request):
            before_request()
            seen.append(asset)
            if asset == "b":
                slow_started.set()
                self.assertTrue(new_done.wait(timeout=5))
                before_request()
            elif asset == "a":
                self.assertTrue(slow_started.wait(timeout=5))
                with closing(sqlite3.connect(self.identity)) as src, src:
                    src.execute("INSERT INTO faces VALUES('c','5','[0,0,1,1]')")
            elif asset == "c":
                new_done.set()
            return "ineligible"

        with (
            patch.object(q, "PeerGate", return_value=lambda _: True),
            patch.object(q, "process", side_effect=process),
        ):
            q.run(self.root, "local", 1, 1, 0.5, "observer", epochs=3)
        self.assertCountEqual(seen, ["a", "b", "c"])
        with closing(q.connect(self.root)) as db:
            self.assertEqual(
                db.execute(
                    "SELECT count(*) FROM jobs WHERE attempts=1 AND status='deferred'"
                ).fetchone(),
                (3,),
            )

    def test_maintenance_error_stops_requests_and_releases_live_claim_for_restart(self):
        in_flight, maintenance = threading.Event(), threading.Event()
        original = q.reconcile

        def sync(root, *, recover_abandoned=True):
            if recover_abandoned:
                return original(root)
            self.assertTrue(in_flight.wait(timeout=3))
            maintenance.set()
            raise ValueError("Identity inventory requires refresh")

        def process(root, asset, backend, endpoint, before_request):
            before_request()
            in_flight.set()
            self.assertTrue(maintenance.wait(timeout=3))
            # Wait until the dispatched stop is visible before the next submit.
            while True:
                before_request()
                time.sleep(0.01)

        with (
            patch.object(q, "PeerGate", return_value=lambda _: True),
            patch.object(q, "reconcile", side_effect=sync),
            patch.object(q, "process", side_effect=process),
            self.assertRaisesRegex(ValueError, "requires refresh"),
        ):
            q.run(self.root, "local", 1, 0, 0.25, "observer", epochs=2)
        with closing(q.connect(self.root)) as db:
            self.assertEqual(
                db.execute(
                    "SELECT count(*) FROM jobs WHERE status='pending' AND attempts=0"
                ).fetchone(),
                (2,),
            )
        for epochs in (0, 13, True):
            with self.subTest(epochs=epochs), self.assertRaises(ValueError):
                q.run(self.root, "local", 1, 0, 1, "observer", epochs=epochs)

    def test_saved_withheld_and_missing_file_recovery(self):
        def process(root, asset, backend, endpoint, before_request):
            before_request()
            with closing(q.connect(root)) as db:
                version = db.execute(
                    "SELECT version FROM jobs WHERE asset=?", (asset,)
                ).fetchone()[0]
            folder = root / "reader-group-activity"
            folder.mkdir(exist_ok=True)
            (folder / (asset + ".json")).write_text(
                json.dumps(
                    {
                        "input_hash": version,
                        "profile": q.PROFILE,
                        "backend": backend,
                        "people": {"f": [1] if asset == "a" else []},
                    }
                )
            )
            return "saved"

        with patch.object(q, "process", side_effect=process):
            q.lane(self.root, "rtx3070", "local", time.monotonic() + 10, lambda _: True)
        self.assertEqual(q.status(self.root)["states"], {"complete": 1, "withheld": 1})
        (self.root / "reader-group-activity/a.json").unlink()
        q.reconcile(self.root)
        self.assertEqual(q.status(self.root)["states"], {"pending": 1, "withheld": 1})

    def test_failures_do_not_poison_queue_and_yield_does_not_charge_retry(self):
        with patch.object(
            q, "process", side_effect=[ValueError("bad row"), q.YieldToPeer()]
        ):
            q.lane(
                self.root, "mac-metal", "local", time.monotonic() + 5, lambda _: True
            )
        with closing(q.connect(self.root)) as db:
            self.assertEqual(
                db.execute(
                    "SELECT asset,status,attempts FROM jobs ORDER BY asset"
                ).fetchall(),
                [("a", "pending", 0), ("b", "error", 1)],
            )

    def test_unknown_peers_recover_at_start_and_between_requests(self):
        # A virtual clock makes the blackout and its boundaries deterministic.
        clock = [0.0]
        requests = []
        claims = []
        observations = iter([False, True, True, False, False, True])

        def process(root, asset, backend, endpoint, before_request):
            claims.append(asset)
            for label_order in ("forward", "reverse"):
                before_request()
                requests.append((label_order, clock[0]))
            return "ineligible"

        with (
            patch.object(q.time, "monotonic", side_effect=lambda: clock[0]),
            patch.object(
                q.time,
                "sleep",
                side_effect=lambda seconds: clock.__setitem__(0, clock[0] + seconds),
            ),
            patch.object(q, "process", side_effect=process),
        ):
            q.lane(
                self.root, "mac-metal", "local", 8, lambda _: next(observations, False)
            )
        self.assertEqual(claims, ["b"])
        self.assertEqual(requests, [("forward", 2), ("reverse", 6)])
        with closing(q.connect(self.root)) as db:
            status, attempts, raw = db.execute(
                "SELECT status,attempts,outcome FROM jobs WHERE asset='b'"
            ).fetchone()
        self.assertEqual((status, attempts), ("deferred", 1))
        self.assertEqual(json.loads(raw)["peer_wait_seconds"], 4.0)

    def test_pause_primary_and_deadline_return_partial_job_without_extra_request(self):
        for stop in ("pause", "primary", "deadline"):
            with self.subTest(stop=stop):
                self.check_interrupted_wait(stop)

    def check_interrupted_wait(self, stop):
        clock = [0.0]
        requests = []
        available = iter([True, True, False])

        def process(root, asset, backend, endpoint, before_request):
            before_request()
            requests.append("forward")
            before_request()
            self.fail("reverse was admitted after a stop")

        def sleep(seconds):
            clock[0] += seconds
            if stop == "pause":
                (self.root / "pause-group-activity").touch()
            elif stop == "primary":
                with (
                    closing(sqlite3.connect(self.root / "library.sqlite3")) as library,
                    library,
                ):
                    library.execute("INSERT INTO jobs VALUES('pending')")

        with (
            patch.object(q.time, "monotonic", side_effect=lambda: clock[0]),
            patch.object(q.time, "sleep", side_effect=sleep),
            patch.object(q, "process", side_effect=process),
        ):
            q.lane(
                self.root,
                "rtx3070",
                "local",
                3,
                lambda _: next(available, False),
            )
        with closing(q.connect(self.root)) as db:
            self.assertEqual(
                db.execute(
                    "SELECT status,attempts,outcome FROM jobs WHERE asset='b'"
                ).fetchone(),
                ("pending", 0, None),
            )
        self.assertEqual(requests, ["forward"])
        (self.root / "pause-group-activity").unlink(missing_ok=True)
        with (
            closing(sqlite3.connect(self.root / "library.sqlite3")) as library,
            library,
        ):
            library.execute("DELETE FROM jobs")

    def test_limited_rtx_accounts_failed_and_successful_calls_across_photos(self):
        clock = [0.0]
        starts = []

        def process(root, asset, backend, endpoint, before_request, after_request):
            for _ in range(2):
                before_request()
                starts.append((asset, clock[0]))
                clock[0] += 4
                after_request(4, asset != "b")
                if asset == "b":
                    raise OSError("transport failed")
            return "ineligible"

        with (
            patch.object(q.time, "monotonic", side_effect=lambda: clock[0]),
            patch.object(
                q.time,
                "sleep",
                side_effect=lambda t: clock.__setitem__(0, clock[0] + t),
            ),
            patch.object(q, "process", side_effect=process),
            patch("builtins.print") as log,
        ):
            q.lane(
                self.root,
                "rtx3070",
                "local",
                30,
                lambda _: True,
                duty=q.RequestDuty(50),
            )
        self.assertEqual(starts, [("b", 0), ("a", 8), ("a", 16)])
        logged = [json.loads(call.args[0]) for call in log.call_args_list]
        self.assertEqual([r["response_returned"] for r in logged], [False, True, True])
        self.assertTrue(
            all(r["cooldown_seconds"] == r["rpc_seconds"] == 4 for r in logged)
        )
        with closing(q.connect(self.root)) as db:
            outcomes = {
                a: json.loads(raw)
                for a, raw in db.execute("SELECT asset,outcome FROM jobs")
            }
        self.assertEqual(outcomes["a"]["rtx_duty_wait_seconds"], 8)
        self.assertEqual(outcomes["b"]["reason"], "OSError")

    def test_cooldown_rechecks_primary_and_returns_unfinished_photo(self):
        clock = [0.0]
        starts = []
        gate = []

        def sleep(seconds):
            clock[0] += seconds
            with (
                closing(sqlite3.connect(self.root / "library.sqlite3")) as primary,
                primary,
            ):
                primary.execute("INSERT INTO jobs VALUES('pending')")

        def process(root, asset, backend, endpoint, before_request, after_request):
            before_request()
            starts.append(clock[0])
            clock[0] += 4
            after_request(4, True)
            before_request()
            self.fail("Submitted a second request while the primary was back")

        with (
            patch.object(q.time, "monotonic", side_effect=lambda: clock[0]),
            patch.object(q.time, "sleep", side_effect=sleep),
            patch.object(q, "process", side_effect=process),
            patch("builtins.print"),
        ):
            q.lane(
                self.root,
                "rtx3070",
                "local",
                30,
                lambda _: gate.append(clock[0]) or True,
                duty=q.RequestDuty(25),
            )
        self.assertEqual(starts, [0])
        self.assertEqual(clock[0], 6)
        self.assertIn(4, gate)
        with closing(q.connect(self.root)) as db:
            self.assertEqual(
                db.execute(
                    "SELECT status,attempts FROM jobs WHERE asset='b'"
                ).fetchone(),
                ("pending", 0),
            )

    def test_limited_request_reservations_share_one_slot_and_use_selected_fraction(
        self,
    ):
        with patch.object(q.time, "monotonic", return_value=8), patch("builtins.print"):
            for percent, expected in ((25, 36), (50, 12), (75, 4)):
                with self.subTest(percent=percent):
                    duty = q.RequestDuty(percent)
                    self.assertEqual(duty.reserve_or_delay(), 0)
                    self.assertGreater(duty.reserve_or_delay(), 0)
                    duty.finish(12, True)
                    self.assertFalse(duty.active)
                    self.assertEqual(duty.reserve_or_delay(), expected)
        for invalid in (0, 101, True, 50.5):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                q.run(
                    self.root, "local", 0, 1, 10, "observer", rtx_duty_percent=invalid
                )

    @staticmethod
    def empty_plan(source):
        return {
            "input_hash": source[2],
            "evidence_hash": "test",
            "people": {f: [] for f in source[1]},
            "claims": {f: [] for f in source[1]},
            "withheld": [],
            "missing": {f: ["action"] for f in source[1]},
        }

    def test_actual_failed_model_request_releases_duty(self):
        asset = str(uuid4())
        boxes = {"f": [0, 0, 1, 1]}
        jpeg = BytesIO()
        Image.new("RGB", (20, 20)).save(jpeg, "JPEG")
        jpeg.seek(0)
        source = ("example.jpg", boxes, q.source_key(asset, "checksum", boxes))
        with (
            patch.object(worker, "current", return_value=source),
            patch.object(
                worker, "plan_for_asset", return_value=self.empty_plan(source)
            ),
            patch.object(worker, "urlopen", return_value=jpeg),
            patch.object(worker, "observe", side_effect=OSError("offline")),
            patch("builtins.print") as log,
            self.assertRaises(OSError),
        ):
            duty = q.RequestDuty(50)
            worker.process(
                self.root,
                asset,
                "rtx3070",
                "local",
                before_request=duty.reserve_or_delay,
                after_request=duty.finish,
            )
        self.assertFalse(duty.active)
        self.assertFalse(json.loads(log.call_args.args[0])["response_returned"])
        self.assertFalse(
            (self.root / "reader-group-activity" / (asset + ".json")).exists()
        )

    def test_failed_shared_scrape_is_closed_until_retry(self):
        peer = q.PeerGate(self.root / "observer")
        good = {
            "workloads": {
                "frigate": {"fresh": True, "observations": {"stats_endpoint_up": 1}},
                "knowledge-index/media-summary": {
                    "fresh": True,
                    "observations": {"primary_in_flight": 0},
                },
                "knowledge-index/caption-recovery": {
                    "fresh": True,
                    "observations": {"pending_recovery_assets_all_backends": 0},
                },
            }
        }
        with (
            patch.object(q.time, "monotonic", side_effect=[1, 1, 3, 11, 11]),
            patch.object(
                q.subprocess,
                "check_output",
                side_effect=[OSError("unavailable"), json.dumps(good)],
            ) as scrape,
        ):
            self.assertFalse(peer("rtx3070"))
            self.assertFalse(peer("rtx3070"))
            self.assertTrue(peer("rtx3070"))
        self.assertEqual(scrape.call_count, 2)

    def test_actual_worker_reports_two_requests_and_reuse_submits_none(self):
        asset = str(uuid4())
        boxes = {"face": [0, 0, 1, 1]}
        source = ("example.jpg", boxes, q.source_key(asset, "checksum", boxes))
        jpeg = BytesIO()
        Image.new("RGB", (20, 20)).save(jpeg, "JPEG")
        jpeg.seek(0)
        calls = iter([1, 2])

        def observe(backend, endpoint, pictures, prompt, schema, output_tokens):
            return {"people": [{"label": next(calls), "actions": []}]}

        with (
            patch.object(worker, "current", return_value=source),
            patch.object(
                worker, "plan_for_asset", return_value=self.empty_plan(source)
            ),
            patch.object(worker, "urlopen", return_value=jpeg) as preview,
            patch.object(worker, "observe", side_effect=observe) as model,
        ):
            self.assertEqual(
                worker.process(self.root, asset, "rtx3070", "local"), "saved"
            )
            record = json.loads(
                (self.root / "reader-group-activity" / (asset + ".json")).read_text()
            )
            self.assertEqual(record["people"], {"face": []})
            self.assertEqual(len(record["timing"]["model_request_seconds"]), 2)
            self.assertGreaterEqual(record["timing"]["thumbnail_read_seconds"], 0)
            self.assertGreaterEqual(record["timing"]["decode_resize_seconds"], 0)
            self.assertEqual(
                worker.process(self.root, asset, "rtx3070", "local"), "reused"
            )
        self.assertEqual(model.call_count, 2)
        preview.assert_called_once()

    def test_changed_source_is_withheld_after_both_real_worker_passes(self):
        asset = str(uuid4())
        boxes = {"face": [0, 0, 1, 1]}
        source = ("example.jpg", boxes, q.source_key(asset, "checksum", boxes))
        for last in (None, ("changed.jpg", boxes, q.source_key(asset, "new", boxes))):
            with self.subTest(source=last):
                jpeg = BytesIO()
                Image.new("RGB", (20, 20)).save(jpeg, "JPEG")
                jpeg.seek(0)
                answers = [{"people": [{"label": n, "actions": []}]} for n in (1, 2)]
                with (
                    patch.object(worker, "current", side_effect=[source, last]),
                    patch.object(
                        worker, "plan_for_asset", return_value=self.empty_plan(source)
                    ),
                    patch.object(worker, "urlopen", return_value=jpeg),
                    patch.object(worker, "observe", side_effect=answers) as model,
                ):
                    self.assertEqual(
                        worker.process(self.root, asset, "mac-metal", "local"),
                        "source_changed",
                    )
                self.assertEqual(model.call_count, 2)
                self.assertFalse(
                    (self.root / "reader-group-activity" / (asset + ".json")).exists()
                )

    def test_fresh_peer_gate(self):
        peers = {
            "frigate": {"fresh": True, "observations": {"stats_endpoint_up": 1}},
            "knowledge-index/media-summary": {
                "fresh": True,
                "observations": {"primary_in_flight": 0},
            },
            "knowledge-index/caption-recovery": {
                "fresh": True,
                "observations": {"pending_recovery_assets_all_backends": 0},
            },
        }
        self.assertTrue(q.peer_available(peers, "rtx3070"))
        self.assertFalse(q.peer_available(peers, "mac-metal"))
        peers["frigate"]["fresh"] = False
        self.assertFalse(q.peer_available(peers, "rtx3070"))
