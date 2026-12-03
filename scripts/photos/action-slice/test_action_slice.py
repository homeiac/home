"""Meaningful source/time, leakage, missingness and output-boundary checks."""
import copy
import json
from pathlib import Path
import tempfile
import unittest

from prepare import prepare,package
from classifier import validate,MODEL,MODEL_DIGEST
from dataset import weak_label
from runner import immutable,evaluate


def rows():
    points=[[10.,10.,0.,1.,1.] for _ in range(39)]
    points[11]=[5.,0.,0.,1.,1.];points[12]=[15.,0.,0.,1.,1.]
    return [dict(track='track1',occurrence='o'+str(i),sample='s'+str(i),time=i/4,
                 pts=i,time_base='1/4',origin_pts=0,binding='unique_parent',landmarks=copy.deepcopy(points)) for i in range(20)]


def case():
    return dict(case_id='case',asset='asset',track='track1',source_sha256='a'*64,
                prepared=prepare(rows(),source_sha256='a'*64,track='track1',center=2.5),
                context={'summary':'A cricket scene','model':'captioner'},
                reference={'label':'other'},split='test')


def response(**overrides):
    doc=dict(action='unknown',start_index=None,end_index=None,evidence_indices=[],reason='insufficient')
    doc.update(overrides)
    return dict(model_digest=MODEL_DIGEST,response={'model':MODEL,'message':{'content':json.dumps(doc)}},
                running={'models':[{'digest':MODEL_DIGEST,'size_vram':1234}]})


class ContractTests(unittest.TestCase):
    def test_actual_time_mapping_and_no_interpolation(self):
        p=case()['prepared'];self.assertLessEqual(len(p['observations']),16)
        self.assertEqual(p['video_decodes'],0)
        self.assertTrue(all(o['time']==o['pts']/4 for o in p['observations']))
    def test_wrong_pts_rejected(self):
        r=rows();r[5]['pts']=100
        with self.assertRaisesRegex(ValueError,'source_time_mapping'):prepare(r,source_sha256='a',track='track1',center=2)
    def test_mixed_tracks_do_not_merge(self):
        r=rows();r.extend({**x,'track':'other'} for x in rows())
        self.assertEqual(prepare(r,source_sha256='a',track='track1',center=2)['quality']['indexed_observations'],17)
    def test_uncertain_parent_and_torso_excluded(self):
        r=rows();r[4]['binding']='ambiguous';r[5]['landmarks'][23][3]=0
        p=prepare(r,source_sha256='a',track='track1',center=2)
        self.assertEqual(p['quality']['missing_or_unusable_observations'],2)
    def test_bad_confidence_rejected(self):
        r=rows();r[4]['landmarks'][0][3]=2
        with self.assertRaisesRegex(ValueError,'invalid_confidence'):prepare(r,source_sha256='a',track='track1',center=2)
    def test_no_reference_or_source_name_in_features(self):
        c=case();c['reference']={'label':'secret_label'};c['source']='secret_filename'
        value=json.dumps(package(c,'pose_context'))
        self.assertNotIn('secret',value);self.assertNotIn('person_id',value)
    def test_context_cannot_localize(self):
        with self.assertRaisesRegex(ValueError,'context_cannot_establish'):validate(case(),'context_only',response(start_index=0,end_index=1))
    def test_out_of_range_bounds_rejected(self):
        with self.assertRaises(ValueError):validate(case(),'pose_time',response(start_index=0,end_index=900))
    def test_bool_index_rejected(self):
        with self.assertRaises(ValueError):validate(case(),'pose_time',response(evidence_indices=[True]))
    def test_wrong_model_rejected(self):
        r=response();r['response']['model']='other'
        with self.assertRaisesRegex(ValueError,'model_provenance'):validate(case(),'pose_time',r)
    def test_attribution_and_source_bounds_remain_honest(self):
        c=case();r=validate(c,'pose_time',response(start_index=0,end_index=1,evidence_indices=[0,1]))
        self.assertIsNone(r['person_id']);self.assertFalse(r['native_accepted'])
        self.assertEqual(r['end']['pts'],c['prepared']['observations'][1]['pts'])
    def test_replay_does_not_truncate_and_drift_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'proof.json';first=immutable(p,{'x':1});stat=p.stat()
            self.assertEqual(immutable(p,{'x':1}),first);self.assertEqual(p.stat().st_mtime_ns,stat.st_mtime_ns)
            with self.assertRaises(ValueError):immutable(p,{'x':2})
            self.assertEqual(json.loads(p.read_bytes()),{'x':1})
    def test_caption_proxy_is_not_claimed_as_accuracy(self):
        c=case();data={'sha256':'s','cases':[c],'training':{}}
        r=evaluate(data,[dict(split='test',mode='pose_time',reference={'label':'other'},result={'action':'other','status':'experimental_candidate'})])
        self.assertIsNone(r['true_action_accuracy']);self.assertIsNone(r['reasonably_accurate'])
        self.assertEqual(r['metrics']['test:pose_time']['caption_reference_agreement'],1)
    def test_ambiguous_caption_is_not_single_action(self):
        self.assertEqual(weak_label('cricket batter and bowler'), 'unknown')

if __name__=='__main__':unittest.main()
