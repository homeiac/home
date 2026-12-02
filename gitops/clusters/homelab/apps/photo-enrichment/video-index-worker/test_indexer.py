"""Regression checks for refusing destructive bootstrap over retained scope."""
import importlib.util
from pathlib import Path
import tempfile
import unittest

spec=importlib.util.spec_from_file_location('indexer',Path(__file__).with_name('indexer.py'))
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)

class BootstrapGuard(unittest.TestCase):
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
