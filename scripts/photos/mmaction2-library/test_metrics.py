"""Ensure collector retention cannot create duplicate or ghost worker series."""
import unittest
import tempfile
from pathlib import Path
from metrics import payload,current_summaries


class Metrics(unittest.TestCase):
    def value(self, observed=1, stage='action'):
        return {'observed': observed, 'states': {'running': 1}, 'counts': {}, 'workers': {},
                'stage_seconds': {}, 'oldest_pending_seconds': 0,
                'active': {'worker': 'gpu', 'backend': 'cuda', 'stage': stage, 'asset': 'a', 'observed': observed}}

    def points(self, value):
        return [(m['name'], p) for m in value['resourceMetrics'][0]['scopeMetrics'][0]['metrics'] for p in m['gauge']['dataPoints']]

    def test_clock_change_never_duplicates_series(self):
        points = self.points(payload(self.value(2), self.value(1)))
        keys = [(name, tuple((a['key'], a['value']['stringValue']) for a in p['attributes'])) for name, p in points]
        self.assertEqual(len(keys), len(set(keys)))

    def test_idle_resets_previous_active_series(self):
        points = self.points(payload(self.value(2, 'idle'), self.value(1)))
        active = [p for name, p in points if name.endswith('worker_active')]
        self.assertEqual([p['asDouble'] for p in active], [0, 0])

    def test_current_pointer_controls_cached_counts_and_first_publication(self):
        class Cursor:
            def __init__(self,rows):self.rows=rows
            def fetchall(self):return self.rows
            def fetchone(self):return self.rows[0]
        class Database:
            current='first';reads=0
            def execute(self,sql,args=()):
                if 'SELECT digest,asset' in sql:return Cursor([(self.current,'asset',900)])
                if 'SELECT min(observed)' in sql:return Cursor([(100,)])
                self.reads+=1
                return Cursor([({'coverage':{'extent_complete':True,'samples':5},
                    'native_face_coverage':{'selected_frames':5,'total_frames':5,'native_progress':{'complete':True}},
                    'faces':[{}] if self.current=='first' else [{},{}],
                    'publication_counts':{'eligible_model_outputs':2},'timings':{'pose_track_face_seconds':1},
                    'windows':[{'models':{'ntu60':{'seconds':2},'ucf101':{'seconds':3}}}],
                    'raw_output_sha256':'same_execution'},)])
        with tempfile.TemporaryDirectory() as directory:
            db=Database();root=Path(directory)
            self.assertEqual(current_summaries(db,root)[0]['first_published'],100)
            current_summaries(db,root);self.assertEqual(db.reads,1)
            db.current='face_revision'
            rows=current_summaries(db,root)
            self.assertEqual(len(rows),1)
            self.assertEqual(rows[0]['counts']['native_faces'],2)
            self.assertEqual(rows[0]['counts']['action_evidence_persisted'],1)
            self.assertEqual(rows[0]['first_published'],100)
            self.assertEqual(db.reads,2)


if __name__ == '__main__':
    unittest.main()
