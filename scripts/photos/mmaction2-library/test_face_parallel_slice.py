"""Protect disjoint membership and the sibling's range-local cooldown."""

import unittest

from face_parallel_slice import next_batches


class ParallelFaceSliceTests(unittest.TestCase):
    def setUp(self):
        self.samples = [{'id': str(index)} for index in range(50)]

    def test_never_selects_frames_from_primary_range(self):
        self.assertEqual(list(next_batches([0, 8, 11], self.samples, {'8', '12', '23'}, set(), 1)),
                         [(12, [12, 23])])

    def test_skips_cooling_range_and_extends_to_final_partial_range(self):
        selected = list(next_batches([24, 35], self.samples, {'3', '36', '48'}, {36}, 3))
        self.assertEqual(selected, [(48, [48])])
        self.assertEqual(list(next_batches([48], self.samples, {'49'}, set(), 1)), [])

    def test_schedules_multiple_disjoint_ranges_within_limit(self):
        pending = {sample['id'] for sample in self.samples}
        selected = list(next_batches([0, 11], self.samples, pending, {24}, 2))
        self.assertEqual(selected, [(12, list(range(12, 24))), (36, list(range(36, 48)))])
