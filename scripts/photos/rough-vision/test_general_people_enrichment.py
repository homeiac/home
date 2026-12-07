"""Regression: a role-free actor still needs a saved life-stage/person/action join."""
import copy
import unittest

from general_contract import project
from general_scale_contract import prepare_result
from test_general_contract import fixture


def example() -> tuple[dict, dict]:
    """Build two people in one retained frame with distinct saved evidence."""
    inp, answer = fixture()
    inp['track_map']['T2'] = 'second-native-track'
    panel = inp['panels'][0]
    panel['observations'] = [
        {'id': f'o{i}', 'track': f'T{i}', 'box': [i * 30, 0, i * 30 + 25, 90],
         'life_stage': 'adult' if i == 1 else 'school_age'} for i in (1, 2)]
    inp['face_links'] = [
        {'observation_id': f'o{i}', 'track': f'T{i}', 'sample_id': 's0',
         'frame_index': 0, 'face_id': f'face-{i}', 'person_id': f'person-{i}',
         'face_box': [i * 30 + 5, 5, i * 30 + 15, 20],
         'frame_sha256': panel['sample']['sha256'], 'geometry': panel['sample']['geometry'],
         'association': 'candidate_unique_same_frame_containment'} for i in (1, 2)]
    unknown = copy.deepcopy(answer['scopes'][0]['description'])
    answer['scopes'][0]['actors'] = [
        {'track': f'T{i}', 'roles': [], 'appearance': unknown, 'face_visibility': unknown,
         'activity': {'value': action, 'confidence': .8, 'evidence_frames': [0],
                      'reason': 'visible', 'uncertainty': 'sampled'}}
        for i, action in ((1, 'Standing beside another person.'), (2, 'Waving.'))]
    return inp, answer


class PeopleEnrichmentTests(unittest.TestCase):
    def test_distinct_people_keep_actions_stages_and_coordinates_without_roles(self):
        inp, answer = example()
        before = copy.deepcopy((inp, answer))
        scope = project(answer, inp)['scopes'][0]
        self.assertEqual((inp, answer), before)
        self.assertEqual(scope['people_enrichment']['status'], 'complete')
        for index, observation in enumerate(scope['people_enrichment']['observations']):
            self.assertEqual(observation['person_id'], f'person-{index + 1}')
            self.assertEqual(observation['life_stage'], ('adult', 'school_age')[index])
            self.assertEqual(observation['activities'][0]['value'],
                             answer['scopes'][0]['actors'][index]['activity']['value'])
            self.assertEqual(scope['actors'][index]['activity']['face_links'], [inp['face_links'][index]])
            self.assertEqual(observation['face_links'][0]['face_box'], inp['face_links'][index]['face_box'])

    def test_unknown_stage_and_late_missing_faces_are_incomplete(self):
        inp, answer = example()
        inp['panels'][0]['observations'][0]['life_stage'] = 'unknown'
        inp['face_links'] = []
        scope = project(answer, inp)['scopes'][0]
        first = scope['people_enrichment']['observations'][0]
        self.assertEqual(scope['people_enrichment']['status'], 'incomplete')
        self.assertEqual(first['missing_fields'], ['life_stage', 'person'])
        self.assertEqual(first['life_stage_status'], 'unknown')
        self.assertEqual(first['life_stage'], 'unknown')
        self.assertTrue(first['activities'])

    def test_face_on_other_frame_sample_or_track_cannot_identify_action(self):
        for field, value in (('frame_index', 1), ('sample_id', 'different'),
                             ('track', 'T2'), ('association', 'none'), ('observation_id', None)):
            with self.subTest(field=field):
                inp, answer = example()
                inp['face_links'][0][field] = value
                scope = project(answer, inp)['scopes'][0]
                self.assertEqual(scope['actors'][0]['activity']['face_links'], [])
                self.assertIsNone(scope['people_enrichment']['observations'][0]['person_id'])

    def test_omitted_or_rejected_actor_remains_accounted_for(self):
        for omitted in (False, True):
            inp, answer = example()
            if omitted:
                answer['scopes'][0]['actors'].pop(0)
            else:
                answer['scopes'][0]['actors'][0]['activity']['evidence_frames'] = [7]
            first = project(answer, inp)['scopes'][0]['people_enrichment']['observations'][0]
            self.assertEqual(first['missing_fields'], ['action'])
            self.assertEqual(first['activities'], [])

    def test_multiple_faces_in_one_body_withhold_person_link(self):
        inp, answer = example()
        inp['face_links'].append({**inp['face_links'][0], 'face_id': 'other-face', 'person_id': 'other-person'})
        first = project(answer, inp)['scopes'][0]['people_enrichment']['observations'][0]
        self.assertIsNone(first['person_id'])
        self.assertIn('person', first['missing_fields'])

    def test_no_stage_result_is_missing_not_a_model_abstention(self):
        inp, answer = example()
        del inp['panels'][0]['observations'][0]['life_stage']
        first = project(answer, inp)['scopes'][0]['people_enrichment']['observations'][0]
        self.assertEqual(first['life_stage_status'], 'missing')
        self.assertIsNone(first['life_stage'])

    def test_typed_result_keeps_join_and_explicit_incomplete_status(self):
        inp, answer = example()
        inp.update(context={}, coverage={}, native_input_sha256='native', tracking={})
        inp['panels'][0]['sample']['frame_index'] = 0
        inp['specialist_enrichment'] = {'results': {}}
        inp['reuse']['supported_pose_observations'] = 0
        inp['panels'][0]['observations'][0]['life_stage'] = 'unknown'
        result = prepare_result('test-run', inp, answer,
            {'version': 1, 'mode': 'finite_saved_result_reuse', 'new_model_calls': 0,
             'specialists': []}, {})
        saved = result['results'][0]['value']['scope']
        self.assertEqual(saved['people_enrichment']['status'], 'incomplete')
        self.assertEqual(saved['actors'][0]['activity']['face_links'][0]['person_id'], 'person-1')


if __name__ == '__main__':
    unittest.main()
