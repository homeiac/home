"""Adversarial source/time/pose support and association tests, independent of models."""
import copy
import unittest
from contracts import actor_windows, face_link, pose_support, resample_indices, retained_pose, validate_samples


def observation(index=0, track='s0/t1', scores=None):
    return {'id': str(index), 'track': track, 'frame_index': index, 'time': index/4,
            'sample_id': 'sample'+str(index), 'scores': [.9]*17 if scores is None else scores,
            'source_sha256': 'a'*64, 'geometry': {'output': [640, 480]}, 'box': [0, 0, 200, 400]}


class Contracts(unittest.TestCase):
    def test_zero_heatmaps_never_admitted(self):
        rows = [observation(i, scores=[.49]*17) for i in range(14)]
        self.assertEqual(actor_windows(rows)[0]['status'], 'insufficient_pose_support')

    def test_only_face_joints_do_not_establish_body(self):
        rows = [observation(i, scores=[.9]*5+[0]*12) for i in range(14)]
        self.assertFalse(pose_support(rows)['sufficient'])

    def test_meaningful_body_span_required(self):
        rows = [observation(i, scores=[.9]*17 if i < 7 else [0]*17) for i in range(14)]
        self.assertFalse(pose_support(rows)['sufficient'])
        self.assertEqual(actor_windows([observation(i) for i in range(14)])[0]['status'], 'ready')

    def test_gap_and_cut_never_join_actor(self):
        rows = [observation(i) for i in range(8)] + [observation(i) for i in range(10, 18)]
        windows = actor_windows(rows)
        self.assertEqual(len(windows), 2)
        self.assertFalse(any('7' in w['observations'] and '10' in w['observations'] for w in windows))
        self.assertEqual(len(actor_windows([observation(i, track='a' if i < 8 else 'b') for i in range(16)])), 2)

    def test_vfr_selects_only_actual_evidence(self):
        mapping = resample_indices([0, .1, .3, .7])
        self.assertEqual(len(mapping['indices']), 48)
        self.assertEqual(mapping['duplicate_selections'], 44)
        self.assertTrue(set(mapping['observed_seconds']) <= {0, .1, .3, .7})

    def test_face_ambiguity_and_wrong_frame(self):
        face = {'face_id': 'f', 'sample_id': 'sample0', 'source_sha256': 'a'*64,
                'geometry': {'output': [640, 480]}, 'box': [30, 40, 70, 90]}
        self.assertEqual(face_link(face, [observation()])['status'], 'candidate_unique_containment')
        self.assertEqual(face_link(face, [observation(), observation(track='b')])['status'], 'ambiguous')
        self.assertEqual(face_link(face, [observation(1)])['status'], 'unlinked')
        face['source_sha256'] = 'b'*64
        self.assertEqual(face_link(face, [observation()])['status'], 'unlinked')

    def test_retained_pose_confidence_is_not_invented(self):
        row = {'id': 'o', 'pose_state': 'supported_roi_pose', 'landmarks': [[1, 2, 3, .8, .6] for _ in range(39)]}
        self.assertEqual(retained_pose(row)['scores'], [.6]*17)
        row['pose_state'] = 'ambiguous_or_missing_body_controls'
        self.assertIsNone(retained_pose(row))

    def test_changed_pts_or_source_rejected(self):
        row = {'id': 's', 'pts': 1, 'origin_pts': 0, 'time_base': '1/10', 'time': .1,
               'source_sha256': 'a'*64, 'sha256': 'b'*64, 'geometry': {'output': [640, 480]}}
        validate_samples([row], 'a'*64)
        wrong = copy.deepcopy(row); wrong['pts'] = 2
        with self.assertRaisesRegex(ValueError, 'source_clock_mismatch'):
            validate_samples([wrong], 'a'*64)
        with self.assertRaisesRegex(ValueError, 'frame_source_mismatch'):
            validate_samples([row], 'c'*64)


if __name__ == '__main__':
    unittest.main()
