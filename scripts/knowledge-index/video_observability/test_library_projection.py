"""Tests for the whole-queue scenario and its native work denominator."""
import hashlib
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from video_observability.library_projection import (
    calibrate, inventory, positive, project, remaining_seconds,
)


class ProjectionTest(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        self.db.execute('CREATE TABLE jobs (duration_ms INTEGER, bytes INTEGER, state TEXT)')
        self.db.executemany('INSERT INTO jobs VALUES (?,?,?)', [
            (31000, 67108864, 'running'), (31001, 100, 'pending'),
            (1000, 67108865, 'blocked_source'), (31001, 67108865, 'pending'),
            (1000, 10, 'complete'), (1000, 10, 'reused'), (1000, 10, 'withheld_metadata')])
        self.training = dict(version=1, elapsed=120, cycles=[
            dict(stage=50, compute=40, other=10, jobs=10, bytes=500, source_seconds=80)])

    def test_scopes_and_recomputed_weighted_total(self):
        self.assertEqual(set(inventory(self.db)), {'long', 'large', 'short', 'long_large'})
        self.assertEqual(project(self.training, {'short': (10, 500, 80)}), 120)
        self.assertEqual(project(self.training, {'large': (10, 1000, 80)}), 180)
        self.assertEqual(project(self.training, {'long': (10, 500, 160)}), 168)
        self.assertEqual(project(self.training, {}), 0)
        self.db.execute("INSERT INTO jobs VALUES (NULL,500,'pending')")
        self.assertIsNone(project(self.training, inventory(self.db)))

    def test_invalid_or_missing_calibration(self):
        for bad in (float('inf'), 0, -1, '1', False):
            with self.subTest(value=bad), self.assertRaises(ValueError):
                positive(bad)
        for elapsed in (0, 99):
            with self.assertRaises(ValueError):
                project({**self.training, 'elapsed': elapsed}, {'short': (10, 500, 80)})
        self.assertIsNone(project(dict(version=2), {}))
        with tempfile.TemporaryDirectory() as out:
            path = Path(out) / 'calibration.json'
            path.write_text(json.dumps(self.training))
            spec = dict(path=str(path), sha256=hashlib.sha256(path.read_bytes()).hexdigest())
            self.assertGreater(remaining_seconds(self.db, spec), 0)
            path.write_text('{}')
            with self.assertRaises(ValueError):
                remaining_seconds(self.db, spec)

    def test_native_receipt_replay_and_dedup(self):
        with tempfile.TemporaryDirectory() as out:
            root = Path(out)
            batch = dict(state='adopted', attempt='one', started=100, released=110,
                         sources=1, completed=1)
            (root / 'progress.json').write_text(json.dumps(dict(batches=[{'state':'staging'}, batch])))
            job = root / 'one'
            job.mkdir()
            (job / 'queue.json').write_text(json.dumps(dict(items=[
                dict(asset='a', native=dict(bytes=100, duration=5000))])))
            (job / 'receipt.json').write_text(json.dumps(dict(
                all_reaped=True, started=103, elapsed=6, completed=[{}], failed=[])))
            baseline = calibrate([root])
            self.assertEqual(project(baseline, {'short': (1, 100, 5)}), 10)
            with self.assertRaises(ValueError):
                calibrate([root, root])
            with self.assertRaises(ValueError):
                calibrate([])


if __name__ == '__main__':
    unittest.main()
