"""Regression checks for refusing destructive bootstrap over retained scope."""
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

spec=importlib.util.spec_from_file_location('indexer',Path(__file__).with_name('indexer.py'))
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)

class BootstrapGuard(unittest.TestCase):
    def test_phase_metrics_exclude_nested_time_and_survive_write_failure(self):
        with tempfile.TemporaryDirectory() as d:
            m=module.PhaseMetrics(Path(d)/'index.prom')
            child=m.wrap('query',lambda:None)
            with patch.object(module.time,'perf_counter',side_effect=[0,1,3,5]):m.wrap('outer',child)()
            self.assertEqual(dict(m.last),{'query':2.,'outer':3.})
            m.complete();self.assertEqual(m.count,1)
            self.assertIn('phase="query"} 2.0',m.path.read_text())
            m.path=Path(d)/'missing'/'index.prom';m.write()
    def test_empty_reaped_destination_allowed(self):
        with tempfile.TemporaryDirectory() as d:module.initial_projection_guard(Path(d),{'old_writers_reaped':True})
    def test_unverified_prior_writers_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaisesRegex(ValueError,'writers_not_reaped'):module.initial_projection_guard(Path(d),{})
    def test_each_legacy_projection_refused(self):
        for name in ('indexed-receipt.json','temporal.sqlite3','projection-proof.json','projection-current','query.json'):
            with self.subTest(name=name),tempfile.TemporaryDirectory() as d:
                p=Path(d);(p/name).write_text('retained')
                with self.assertRaisesRegex(ValueError,'verified_migration'):module.initial_projection_guard(p,{'old_writers_reaped':True})
                self.assertEqual((p/name).read_text(),'retained')
    def test_broken_alias_is_not_empty_scope(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/'projection-current').symlink_to(p/'missing')
            with self.assertRaisesRegex(ValueError,'verified_migration'):module.initial_projection_guard(p,{'old_writers_reaped':True})

if __name__=='__main__':unittest.main()

class CompletedPhaseMetrics(unittest.TestCase):
    def test_inflight_attempt_cannot_overwrite_completed_phase_values(self):
        with tempfile.TemporaryDirectory() as d:
            m=module.PhaseMetrics(Path(d)/'index.prom');m.last.update(hash=0.,append_delta=0.,postgres_insert=.15);m.complete()
            m.last.clear();m.last.update(hash=999.);m.write()
            text=m.path.read_text()
            self.assertIn('household_video_index_completed_phase_seconds{phase="hash"} 0.0',text)
            self.assertIn('household_video_index_completed_phase_seconds{phase="postgres_insert"} 0.15',text)
            self.assertNotIn('completed_phase_seconds{phase="hash"} 999',text)
