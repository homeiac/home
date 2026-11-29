"""Check snapshot separation, closed label sets and missing-data behavior."""

import json
import tempfile
import unittest
from pathlib import Path

from age_metrics import FIELDS, render


class AgeMetricsTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def receipt(self, filename, **changes):
        values = dict.fromkeys(FIELDS, 0)
        values.update(scanned_faces=3, changed_categories=2, categories_withheld=1,
                      categories_reclassified=1, unchanged_categories=1, observed=40, elapsed_seconds=1.5)
        values.update(changes)
        (self.root / filename).write_text(json.dumps(values))

    def test_first_pass_persists_across_zero_change_refresh(self):
        self.receipt("age-tag-backfill.json", private_face_id="private-value")
        self.receipt("age-tag-progress.json", changed_categories=0, categories_withheld=0,
                     categories_reclassified=0, unchanged_categories=3)
        values = render(self.root)
        self.assertIn('scope="backfill",measure="changed_categories"} 2', values)
        self.assertIn('scope="latest",measure="changed_categories"} 0', values)
        self.assertIn('stage="library-age-tag-backfill",state="complete"} 2', values)
        self.assertIn('stage="library-age-tag-refresh",state="reused"} 3', values)
        self.assertNotIn("private", values)

    def test_missing_and_invalid_receipts_remain_distinct_from_measured_zero(self):
        self.assertNotIn("scope=", render(self.root))
        self.receipt("age-tag-progress.json", changed_categories=-1)
        self.assertIn('receipt_valid{scope="latest"} 0', render(self.root))
        self.assertNotIn('measure=', render(self.root))
        self.receipt("age-tag-progress.json", changed_categories=1)
        self.assertNotIn('measure=', render(self.root))
        self.receipt("age-tag-progress.json", elapsed_seconds=float("nan"))
        self.assertNotIn('measure=', render(self.root))
        self.receipt("age-tag-progress.json", evidence_unknown=True)
        self.assertNotIn('measure=', render(self.root))
        (self.root / "age-tag-progress.json").write_text("{")
        self.assertNotIn('measure=', render(self.root))
