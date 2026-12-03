"""Reject stale sources and coherently shifted PG time/track metadata."""
import copy
import hashlib
import json
from pathlib import Path
import stat
import tempfile
import unittest
from unittest.mock import patch

from binding import verify
from classifier import request
from prepare import digest
from runner import immutable
from test_action_slice import rows,case


class NativeBindingTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        self.rows=rows();source='a'*64;points=self.rows
        self.payload={'source_sha256':source,'key':'key','profile':{'models':['b427c4355cf59deec16e624c5639d485e7bf1af1dd0106d7650519ce6350ce8c']},
                      'samples':[{'id':r['sample'],'pts':r['pts'],'time':r['time'],'origin_pts':0,'time_base':'1/4','source_sha256':source} for r in points],
                      'observations':[{'id':r['occurrence'],'sample_id':r['sample'],'time':r['time'],'landmarks':r['landmarks']} for r in points]}
        self.payload_pin=hashlib.sha256(json.dumps(self.payload,sort_keys=True).encode()).hexdigest()
        self.manifest=self.root/'native.json';self.manifest.write_text(json.dumps({'payload':self.payload,'sha256':self.payload_pin}))
        action={'evidence_key':'key','bindings':[{'occurrence':r['occurrence'],'state':r['binding'],'track_id':r['track']} for r in points]}
        path=self.root/'key-actions.json';path.write_text(json.dumps(action));self.binding=hashlib.sha256(path.read_bytes()).hexdigest()
        self.job={'asset':'asset','source_version':'current-version','evidence_manifest':str(self.manifest)}
        self.stages=[dict(asset='asset',source_version='current-version',stage='joints',reference=str(self.manifest),digest=hashlib.sha256(self.manifest.read_bytes()).hexdigest())]
    def check(self):return verify(self.job,self.stages,str(self.manifest),self.payload_pin,self.rows,self.binding)
    def test_valid_native_projection(self):self.assertEqual(self.check()[1]['rows_verified'],20)
    def test_stale_manifest_rejected(self):
        self.job['evidence_manifest']=str(self.root/'new.json')
        with self.assertRaisesRegex(ValueError,'current_native_manifest'):self.check()
    def test_stale_stage_version_rejected(self):
        self.stages[0]['source_version']='old'
        with self.assertRaisesRegex(ValueError,'current_native_stage'):self.check()
    def test_blank_digest_rejected(self):
        self.stages[0]['digest']=''
        with self.assertRaisesRegex(ValueError,'current_native_stage'):self.check()
    def test_coherent_shifted_pg_clock_rejected(self):
        for r in self.rows:r['time']+=10;r['pts']+=40
        with self.assertRaisesRegex(ValueError,'pg_native_observation'):self.check()
    def test_track_sample_and_binding_changes_rejected(self):
        for key,new in [('track','different'),('sample','other'),('binding','ambiguous'),('origin_pts',8),('time_base','1/8')]:
            with self.subTest(key=key):
                old=self.rows[0][key];self.rows[0][key]=new
                with self.assertRaisesRegex(ValueError,'pg_native_observation'):self.check()
                self.rows[0][key]=old
    def test_changed_landmarks_rejected(self):
        self.rows[0]['landmarks']=copy.deepcopy(self.rows[0]['landmarks']);self.rows[0]['landmarks'][0][0]+=1
        with self.assertRaisesRegex(ValueError,'pg_native_landmark'):self.check()
    def test_missing_occurrence_rejected(self):
        self.rows.pop()
        with self.assertRaisesRegex(ValueError,'native_occurrence'):self.check()
    def test_changed_binding_file_rejected(self):
        (self.root/'key-actions.json').write_text('{}')
        with self.assertRaisesRegex(ValueError,'track_binding_digest'):self.check()
    def test_directory_synced_after_file(self):
        import os
        kinds=[];real=os.fsync
        def sync(fd):
            kinds.append('directory' if stat.S_ISDIR(os.fstat(fd).st_mode) else 'file');real(fd)
        with patch('runner.os.fsync',side_effect=sync):immutable(self.root/'proof.json',{'x':1})
        self.assertEqual(kinds,['file','directory'])
    def test_retry_has_distinct_identity(self):
        self.assertNotEqual(request(case(),'pose_time','dataset',attempt='initial')['sha256'],request(case(),'pose_time','dataset',attempt='retry-1')['sha256'])

if __name__=='__main__':unittest.main()

class FrozenAttemptTests(unittest.TestCase):
    def test_invalid_raw_retained_replay_labelled_and_retry_distinct(self):
        import runner
        from test_action_slice import response
        actual_path=Path
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);state=root/'state';(state/'action-slice').mkdir(parents=True)
            data={'cases':[case()],'training':{}};data['sha256']=digest(data)
            dataset=root/'dataset.json';dataset.write_text(json.dumps(data))
            source={'files':{'runner.py':hashlib.sha256(Path(runner.__file__).read_bytes()).hexdigest()}}
            def routed(value,*parts):
                p=actual_path(value,*parts)
                return state if str(p)=='/var/lib/household-video/coordinator-v1' else p
            with patch.object(runner,'Path',routed),patch.object(runner,'MODES',('pose_time',)),patch.object(runner,'publish_dataset'),patch.object(runner,'publish_result'),patch.object(runner,'infer',side_effect=[response(start_index=999,end_index=999),response()]) as model:
                for name,attempt in [('first','initial'),('replay','initial'),('retry','explicit-retry')]:
                    folder=root/name;folder.mkdir();(folder/'source.json').write_text(json.dumps(source))
                    with patch('sys.argv',['runner','--root',str(folder),'--dataset',str(dataset),'--attempt',attempt]),patch('builtins.print'):runner.main()
                self.assertEqual(model.call_count,2)
            first=json.loads((root/'first/evaluation.json').read_bytes());replay=json.loads((root/'replay/evaluation.json').read_bytes())
            receipt=json.loads(Path(first['cases'][0]['receipt']).read_bytes())
            self.assertIn('response',receipt['raw']);self.assertEqual(receipt['result']['status'],'error')
            self.assertEqual(first['execution_counts'],{'new_inference':1})
            self.assertEqual(replay['execution_counts'],{'replayed_receipt':1})
