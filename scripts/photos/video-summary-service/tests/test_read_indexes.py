"""Do not accept a valid index name collision as a completed migration."""
import unittest
from provision_read_indexes import matches_definition,repair_required


class ReadIndexTests(unittest.TestCase):
    def test_same_name_must_match_relation_columns_and_direction(self):
        requested='CREATE INDEX CONCURRENTLY IF NOT EXISTS summary_test ON household_video_action_evaluation.enrichment_runs (video_id,version_id,committed_at DESC,run)'
        actual='CREATE INDEX summary_test ON household_video_action_evaluation.enrichment_runs USING btree (video_id, version_id, committed_at DESC, run)'
        self.assertTrue(matches_definition(requested,actual))
        for wrong in (actual.replace('enrichment_runs','rough_tasks'),
                      actual.replace('video_id, version_id','version_id, video_id'),
                      actual.replace(' DESC',''),actual.replace(', run)',')')):
            self.assertFalse(matches_definition(requested,wrong))

    def test_repair_refuses_valid_foreign_active_or_unapproved_indexes(self):
        requested='CREATE INDEX CONCURRENTLY IF NOT EXISTS summary_test ON household_video_action_evaluation.enrichment_runs (video_id)'
        info={'definition':'CREATE INDEX summary_test ON household_video_action_evaluation.enrichment_runs USING btree (video_id)',
              'valid':False,'building':False}
        self.assertTrue(repair_required(requested,info,True))
        self.assertFalse(repair_required(requested,None,True))
        self.assertFalse(repair_required(requested,{**info,'valid':True},True))
        for candidate,approved in [(info,False),({**info,'building':True},True),
             ({**info,'definition':info['definition'].replace('(video_id)','(run)')},True)]:
            with self.assertRaises(ValueError):repair_required(requested,candidate,approved)
