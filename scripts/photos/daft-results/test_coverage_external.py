"""An external report cannot upgrade a different native source or digest."""
import copy
import time
import unittest
import hashlib
import json
from pathlib import Path
import tempfile

from coverage_external import merge, load, READERS, VALIDATORS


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

    def test_only_pinned_frozen_execution_report_is_loaded(self):
        with tempfile.TemporaryDirectory() as directory:
            reader=next(iter(READERS));validator=next(iter(VALIDATORS))
            self.other['custody_host']='mac'
            doc={'host':'mac','observed':time.time(),'videos':[self.other],
                 'validator_sha256':validator,'reader_sha256':reader,
                 'verification':'native_stage_digest_and_frame_presence',
                 'execution':{'validator_frozen_bytes_sha256':validator,'reader_before_sha256':reader,'reader_after_sha256':reader}}
            def write(value):
                for p in Path(directory).glob('*'):p.unlink()
                raw=json.dumps(value,sort_keys=True).encode()
                (Path(directory)/(hashlib.sha256(raw).hexdigest()+'.json')).write_bytes(raw)
            write(doc)
            self.assertIn('a',load(directory))
            doc['execution']['reader_after_sha256']='changed'
            write(doc)
            self.assertEqual(load(directory),{})
            doc.pop('execution');write(doc)
            self.assertEqual(load(directory),{})


if __name__ == '__main__':
    unittest.main()
