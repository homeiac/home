"""Coverage must reject missing or altered evidence and preserve valid negatives."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from evidence_coverage import action_coverage, stage_coverage, scan
import sqlite3


class CoverageTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.path = self.root / 'joints.json'
        self.payload = {'key': 'key', 'source_sha256': 'source', 'samples': [
            {'id': 's', 'file': 's.jpg'}], 'observations': []}
        self.write()

    def write(self):
        raw = json.dumps({'payload': self.payload, 'sha256': hashlib.sha256(
            json.dumps(self.payload, sort_keys=True).encode()).hexdigest()}).encode()
        self.path.write_bytes(raw)
        self.record = {'reference': str(self.path), 'digest': hashlib.sha256(raw).hexdigest()}

    def test_missing_frame_is_not_recorded(self):
        result, _ = stage_coverage([self.record])
        self.assertEqual(result['state'], 'missing_frames')
        (self.root / 's.jpg').write_bytes(b'retained')
        result, _ = stage_coverage([self.record])
        self.assertEqual(result['state'], 'recorded')
        self.assertEqual(result['supported_poses'], 0)

    def test_altered_manifest_and_wrong_source_rejected(self):
        self.path.write_text(self.path.read_text() + ' ')
        self.assertEqual(stage_coverage([self.record])[0]['state'], 'invalid')
        self.write()
        self.assertEqual(stage_coverage([self.record], source_sha='other')[0]['state'], 'invalid')

    def test_empty_actions_distinct_from_missing_and_wrong_binding(self):
        self.assertEqual(action_coverage(self.path, self.payload)['state'], 'missing')
        p = self.root / 'key-actions.json'
        v = {'evidence_key': 'key', 'bindings': [], 'actions': [],
             'policy': {'version': 'whole-video-anonymous-wrist-v1'}}
        p.write_text(json.dumps(v))
        result = action_coverage(self.path, self.payload)
        self.assertEqual((result['state'], result['candidates']), ('recorded', 0))
        self.assertIsNone(result['semantic_labels'])
        v['bindings'] = [{'occurrence': 'invented'}]
        p.write_text(json.dumps(v))
        self.assertEqual(action_coverage(self.path, self.payload)['state'], 'invalid')

    def test_unbound_canonical_is_not_verified(self):
        self.assertEqual(stage_coverage([], str(self.path))[0]['state'], 'unbound_manifest')
        for digest in (None, '', 'not-a-digest'):
            self.assertEqual(stage_coverage([{**self.record, 'digest':digest}], str(self.path))[0]['state'], 'unbound_manifest')

    def test_malformed_action_container_rejected(self):
        (self.root / 'key-actions.json').write_text(json.dumps({'evidence_key':'key',
            'bindings':[], 'actions':'not-a-list','policy':{'version':'whole-video-anonymous-wrist-v1'}}))
        self.assertEqual(action_coverage(self.path, self.payload)['state'], 'invalid')
        (self.root / 'key-actions.json').write_text(json.dumps({'evidence_key':'key',
            'bindings':[], 'actions':[], 'policy':None}))
        self.assertEqual(action_coverage(self.path, self.payload)['state'], 'invalid')

    def test_prior_scan_cannot_hide_deleted_frame_or_changed_manifest(self):
        (self.root / 's.jpg').write_bytes(b'frame')
        with sqlite3.connect(self.root / 'queue.sqlite3') as db:
            db.execute('CREATE TABLE jobs(asset,source_version,source,state,evidence_manifest)')
            db.execute('CREATE TABLE temporal_stages(asset,source_version,stage,profile,reference,digest,attempt)')
            db.execute('INSERT INTO jobs VALUES (?,?,?,?,?)', ('asset','v','a.mov','complete',str(self.path)))
            for stage in ('frames','joints'):
                db.execute('INSERT INTO temporal_stages VALUES (?,?,?,?,?,?,?)', ('asset','v',stage,'profile',str(self.path),self.record['digest'],'attempt'))
        first = scan(self.root)
        self.assertEqual(first['videos'][0]['frames']['state'], 'recorded')
        (self.root / 's.jpg').unlink()
        self.assertEqual(scan(self.root, first)['videos'][0]['frames']['state'], 'missing_frames')
        (self.root / 's.jpg').write_bytes(b'frame')
        stat = self.path.stat()
        self.path.write_bytes(self.path.read_bytes().replace(b'"source"',b'"change"'))
        import os
        os.utime(self.path, ns=(stat.st_atime_ns,stat.st_mtime_ns))
        self.assertEqual(scan(self.root, first)['videos'][0]['frames']['state'], 'invalid')

    def test_unfinished_stage_updates_do_not_invalidate_completed_cohort(self):
        (self.root / 's.jpg').write_bytes(b'frame')
        with sqlite3.connect(self.root / 'queue.sqlite3') as db:
            db.execute('CREATE TABLE jobs(asset,source_version,source,state,evidence_manifest)')
            db.execute('CREATE TABLE temporal_stages(asset,source_version,stage,profile,reference,digest,attempt)')
            db.executemany('INSERT INTO jobs VALUES (?,?,?,?,?)', [('asset','v','a.mov','complete',str(self.path)),('unfinished','v','b.mov','running',None)])
            for stage in ('frames','joints'):
                db.execute('INSERT INTO temporal_stages VALUES (?,?,?,?,?,?,?)', ('asset','v',stage,'profile',str(self.path),self.record['digest'],'attempt'))
        import evidence_coverage
        original = evidence_coverage.inspect
        def concurrent(job, stages):
            with sqlite3.connect(self.root / 'queue.sqlite3') as db:
                db.execute('INSERT INTO temporal_stages VALUES (?,?,?,?,?,?,?)', ('unfinished','v','frames','profile','missing','digest','attempt'))
            return original(job, stages)
        with patch.object(evidence_coverage, 'inspect', side_effect=concurrent):
            self.assertEqual(scan(self.root)['completed_videos'],1)


if __name__ == '__main__':
    unittest.main()
