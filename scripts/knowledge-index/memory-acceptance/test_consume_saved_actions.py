"""Check admission and atomic queue accounting for the evidence-only consumer."""
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from consume_saved_actions import consume_one

class TestConsumption(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name)
        (self.root/"reader-group-activity").mkdir()
        self.queue=sqlite3.connect(":memory:");self.addCleanup(self.queue.close)
        self.queue.execute("CREATE TABLE jobs(asset,version,status,outcome,updated)")
        self.queue.execute("INSERT INTO jobs VALUES('asset','v','pending',NULL,NULL)")
        self.queue.commit()
        self.plan=dict(input_hash="v",missing={},withheld=[],claims={"actor":[{"verb":"sits"}]})

    def test_open_or_claimed_work_does_not_publish(self):
        for state,missing,expected in [("running",{},"claimed_elsewhere"),("pending",{"f":["action"]},"open_slots")]:
            self.queue.execute("UPDATE jobs SET status=?",(state,));self.queue.commit()
            with patch("consume_saved_actions.plan_for_asset",return_value=dict(self.plan,missing=missing)), patch("consume_saved_actions.process") as worker:
                self.assertEqual(consume_one(self.root,self.queue,"asset","v"),expected)
                worker.assert_not_called()

    def test_readback_then_mark_reused(self):
        def save(root,asset,backend,endpoint,reuse_only):
            self.assertIsNone(endpoint);self.assertTrue(reuse_only)
            out=dict(input_hash="v",route_profile="r",dependency_marker="m",backend=backend,evidence_hash="e",
                     unresolved={},withheld=[],timing={"model_request_seconds":[]},people={"actor":[]},saved_claims=self.plan["claims"])
            (root/"reader-group-activity"/"asset.json").write_text(json.dumps(out))
            return "saved"
        with patch("consume_saved_actions.plan_for_asset",return_value=self.plan),patch("consume_saved_actions.process",side_effect=save):
            self.assertEqual(consume_one(self.root,self.queue,"asset","v"),"saved_and_read_back")
        status,outcome=self.queue.execute("select status,outcome from jobs").fetchone()
        self.assertEqual(status,"reused");self.assertEqual(json.loads(outcome)["model_calls"],0)
