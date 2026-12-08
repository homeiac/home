"""Protect disjoint membership and the sibling's range-local cooldown."""

import unittest

from face_parallel_slice import next_batch


class ParallelFaceSliceTests(unittest.TestCase):
    def setUp(self):
        self.samples = [{'id': str(index)} for index in range(50)]

    def test_never_selects_frames_from_primary_range(self):
        self.assertEqual(next_batch([0, 8, 11], self.samples, {'8', '12', '23'}, set()),
                         (12, [12, 23]))

    def test_skips_cooling_range_and_extends_to_final_partial_range(self):
        selected = next_batch([24, 35], self.samples, {'3', '36', '48'}, {36})
        self.assertEqual(selected, (48, [48]))
        self.assertIsNone(next_batch([48], self.samples, {'49'}, set()))
