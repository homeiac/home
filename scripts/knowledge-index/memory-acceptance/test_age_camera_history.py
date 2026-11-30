"""Check the bounds of the cross-photo camera-clock warning."""

import unittest

from age_camera_history import camera_clock_conflicts


class CameraHistoryTest(unittest.TestCase):
    def test_scope_year_and_distinct_ordered_references(self):
        rows = [
            ("one", "a/Photos from 2002/IMG_0012(1).JPG", "v", "camera", "M"),
            ("two", "a/Photos from 2004/IMG_0018.JPG", "v", "camera", "M"),
            ("bad", "a/Photos from 2010/IMG_0009.JPG", "v", "camera", "M"),
            ("subject", "a/Photos from 2010/IMG_0006.JPG", "v", "camera", "M"),
            ("alternate", "a/Photos from 2010/IMG_0006.JPG", "v", "camera", "M2"),
            ("folder", "b/IMG_0006.JPG", "v", "camera", "M"),
            ("newyear", "a/Photos from 2011/IMG_0007.JPG", "v", "camera", "M"),
            ("no-model", "a/IMG_0005.JPG", "v", "camera", None),
            ("no-counter", "a/Scan.JPG", "v", "camera", "M"),
            ("stale", "a/IMG_0002.JPG", "new", "camera", "M"),
        ]
        facts = {
            r[0]: {"date": "2010-05-01", "reliability": "corroborated", "checksum": "v"}
            for r in rows
        }
        facts["newyear"]["date"] = "2011-01-01"
        approved = {
            "one": {"confirmed_capture_date": "2002-01-01"},
            "two": {"confirmed_capture_date": "2004-01-01"},
        }

        def results():
            return camera_clock_conflicts(rows, facts, approved, {"bad"})

        self.assertEqual(
            results(),
            {"subject": {"reviewed_anchors": ["one", "two"], "disputed_source": "bad"}},
        )
        approved["one"]["confirmed_capture_date"] = "2005-01-01"
        self.assertEqual(results(), {})
        del approved["two"]
        self.assertEqual(results(), {})
