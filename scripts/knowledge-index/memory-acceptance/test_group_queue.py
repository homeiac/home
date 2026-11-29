"""A real queue database with synthetic photo IDs and a mocked inference boundary."""

import json
import sqlite3
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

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
