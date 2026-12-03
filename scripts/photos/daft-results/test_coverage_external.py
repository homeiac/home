"""An external report cannot upgrade a different native source or digest."""
import copy
import time
import unittest

from coverage_external import merge


class ExternalTest(unittest.TestCase):
    def setUp(self):
        self.native = {'asset':'a','source_version':'v','stage':'joints','profile':'p',
                       'reference':'/mac/joint.json','digest':'a'*64,'attempt':'attempt'}
        stage = {'state':'recorded','source_sha256':'s','receipts':[{
            'path':self.native['reference'],'sha256':self.native['digest'],'native_stage':self.native}]}
        self.row = {'asset':'a','source_version':'v','source':'movie',
                    **{k:{'state':'missing_manifest'} for k in ('frames','joints','actions')}}
        self.other = {**copy.deepcopy(self.row),'checked_at':time.time(),
                      **{k:copy.deepcopy(stage) for k in ('frames','joints','actions')}}
        self.external = {'a':(self.other,{'observed':time.time(),'host':'mac','sha256':'proof','path':'proof.json'})}

    def run_merge(self):
        return merge(copy.deepcopy(self.row),[self.native],self.external,self.native['reference'])

    def test_matching_snapshot_retains_remote_location_and_original_paths(self):
        result = self.run_merge()
        self.assertEqual(result['frames']['state'],'recorded_on_mac')
        self.assertEqual(result['frames']['receipts'][0]['path'],'/mac/joint.json')
        self.assertEqual(result['joints']['custody_host'],'mac')

    def test_changed_version_digest_attempt_or_future_snapshot_cannot_upgrade(self):
        for field in ('source_version','source'):
            old=self.other[field];self.other[field]='changed'
            self.assertEqual(self.run_merge()['joints']['state'],'missing_manifest')
            self.other[field]=old
        for field in ('digest','attempt'):
            old=self.native[field];self.native[field]='changed'
            self.assertEqual(self.run_merge()['joints']['state'],'missing_manifest')
            self.native[field]=old
        self.other['checked_at']=time.time()+100
        self.assertEqual(self.run_merge()['joints']['state'],'missing_manifest')

    def test_completed_cohort_and_local_proof_are_preserved(self):
        self.row['asset']='different'
        self.assertEqual(self.run_merge()['joints']['state'],'missing_manifest')
        self.row['asset']='a';self.row['frames']={'state':'recorded','local':True}
        self.assertEqual(self.run_merge()['frames'],{'state':'recorded','local':True})


if __name__ == '__main__':
    unittest.main()
