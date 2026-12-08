"""Exercise incremental summary policy using synthetic bound chunk claims."""
import unittest

from general_contract import schema
from general_scale_contract import scoped_input
from general_summary_revision import impact_decision, plan_revision, revision_schema
from test_general_scale_contract import packet


def child(scope: str, value: str | None = None, status: str = 'pending') -> dict:
    result = {'task': scope, 'scope': scope, 'status': status, 'result_digest': None, 'reason': None,
              **{key: packet()[key] for key in ('asset', 'source_version', 'source_sha256', 'binding_digest')}}
    if value is not None:
        result.update(status='complete', run='run-'+scope, chunk_id='chunk-'+scope, result_digest='digest-'+scope,
                      result={'description': {'value': value, 'usable_confidence': 0.8},
                              'frame_indices': [int(scope.removeprefix('clip-'))]})
    return result


class SummaryRevisionTests(unittest.TestCase):
    def test_out_of_order_draft_only_uses_completed_witnesses(self):
        children = [child('clip-0'), child('clip-1', 'The runner crosses the finish line')]
        revision = plan_revision(children, None, minimum_frames=1)
        self.assertFalse(revision['final'])
        self.assertEqual(revision['mode'], 'initial')
        self.assertEqual(revision['considered_runs'], ['run-clip-1'])
        scoped = scoped_input(packet(), 'video', children, incremental=True)
        self.assertEqual(scoped['scopes'][0]['frame_indices'], [1])
        self.assertEqual([segment['id'] for segment in scoped['audio_segments']], ['late'])
        self.assertEqual(scoped['chunk_results'][0]['status'], 'pending')

    def test_repeat_only_advances_final_coverage_and_replay_is_a_noop(self):
        earlier = child('clip-1', 'Runner crosses the finish line')
        before = [child('clip-0'), earlier]
        previous = {'run': 'draft', 'scope': earlier['result'], 'revision': plan_revision(before, None, minimum_frames=1)}
        self.assertIsNone(plan_revision(before, previous))
        result = plan_revision([child('clip-0', '  runner  CROSSES the finish line '), earlier], previous)
        self.assertTrue(result['final'])
        self.assertEqual(result['mode'], 'carry')
        self.assertEqual(result['considered_runs'], ['run-clip-0', 'run-clip-1'])

    def test_late_correction_requires_review_of_the_exact_new_scope(self):
        later = child('clip-0', 'The runner stops before the finish line')
        earlier = child('clip-1', 'Runner crosses the finish line')
        previous = {'run': 'draft', 'scope': earlier['result'],
                    'revision': plan_revision([child('clip-0'), earlier], None, minimum_frames=1)}
        revision = plan_revision([later, earlier], previous)
        self.assertEqual(revision['mode'], 'review')
        self.assertEqual(revision['candidate_scopes'], ['clip-0'])
        output_schema = revision_schema(schema())
        self.assertIn('summary_impact', output_schema['required'])
        self.assertNotIn('uniqueItems', output_schema['properties']['summary_impact']['properties']['chunk_scopes'])
        with self.assertRaisesRegex(ValueError, 'summary_impact_scope'):
            impact_decision({'summary_impact': {'decision': 'material', 'chunk_scopes': ['clip-1'], 'reason':'fixture'}}, revision)
        impact = {'decision':'material', 'chunk_scopes':['clip-0'], 'reason':'Corrects the outcome'}
        self.assertEqual(impact_decision({'summary_impact':impact}, revision), impact)
        covered = {'decision':'already_covered','chunk_scopes':[],'reason':'Same event'}
        self.assertEqual(impact_decision({'summary_impact':covered,'scopes':[]}, revision), covered)
        with self.assertRaisesRegex(ValueError, 'coverage_review_must_not_rewrite_prose'):
            impact_decision({'summary_impact':covered,'scopes':[{}]}, revision)

    def test_withheld_chunk_advances_coverage_without_touching_the_summary(self):
        earlier = child('clip-1', 'Runner crosses the finish line')
        previous = {'run':'draft', 'scope':earlier['result'],
                    'revision':plan_revision([child('clip-0'), earlier], None, minimum_frames=1)}
        result = plan_revision([child('clip-0', status='withheld'), earlier], previous)
        self.assertTrue(result['final'])
        self.assertEqual(result['mode'], 'carry')

    def test_initial_frame_floor_deduplicates_overlap_and_terminal_still_finalizes(self):
        first = child('clip-0', 'A player waits')
        second = child('clip-1', 'The same player waits')
        first['result']['frame_indices'] = [1, 2, 3]
        second['result']['frame_indices'] = [2, 3]
        third = child('clip-2')
        self.assertIsNone(plan_revision([first, second, third], None))
        second['result']['frame_indices'].append(4)
        result = plan_revision([first, second, third], None)
        self.assertEqual(result['completed_witness_frames'], 4)
        self.assertFalse(result['final'])
        result = plan_revision([first, child('clip-1', status='withheld')], None)
        self.assertTrue(result['final'])

    def test_no_early_draft_without_a_saved_chunk(self):
        self.assertIsNone(plan_revision([child('clip-0')], None))
        empty = child('clip-0', 'unknown')
        empty['result']['frame_indices'] = []
        self.assertIsNone(plan_revision([empty, child('clip-1')], None, minimum_frames=0))
        result = plan_revision([child('clip-0', status='withheld')], None)
        self.assertTrue(result['final'])
        self.assertEqual(result['mode'], 'initial')
