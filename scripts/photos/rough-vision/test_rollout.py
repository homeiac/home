"""Counterexamples for sparse coverage, actor binding and trace causality."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from rollout_contract import clip_plan,project,ATTRIBUTES

class ContractTests(unittest.TestCase):
    def test_tail_and_scene_and_gap_are_accounted_without_bridge(self):
        samples=[{'frame_index':i,'time':i*.25,'scene':0} for i in range(35)]
        samples += [{'frame_index':35,'time':12.,'scene':0},{'frame_index':36,'time':12.25,'scene':1}]
        clips=clip_plan(samples)
        self.assertEqual({i for c in clips for i in c['frame_indices']},set(range(37)))
        self.assertTrue(all(not ({34,35}<=set(c['frame_indices'])) for c in clips))
        self.assertTrue(all(not ({35,36}<=set(c['frame_indices'])) for c in clips))
        self.assertEqual(clips[-1]['frame_indices'],[36])
    def fixture(self):
        inp={'asset':'a','source_version':'v','source_sha256':'s','binding_digest':'b','scope':'clip','start':0,'end':1,'tracks':['t'],
            'panels':[{'frame_index':0,'sample':{'id':'s','pts':0},'observations':[{'id':'o','track':'t','box':[0,0,10,10]}]}]}
        claims={k:{'value':'unknown','confidence':None,'evidence_frames':[],'reason':'unassessable','uncertainty':'unknown'} for k in ATTRIBUTES}
        answer={'actors':[{'track':'t','claims':claims}],'scene':'unknown','coverage_caveat':'sparse','conflicts':[]}
        return inp,answer
    def test_unknown_numeric_is_retained_but_unusable(self):
        inp,answer=self.fixture();answer['actors'][0]['claims']['role']['confidence']=.99
        result=project(answer,inp)['actors'][0]['claims']['role']
        self.assertEqual(result['confidence'],.99);self.assertIsNone(result['usable_confidence']);self.assertEqual(result['binding_status'],'rejected')
    def test_actor_swap_and_out_of_scope_do_not_bind(self):
        inp,answer=self.fixture();c=answer['actors'][0]['claims']['role'];c.update(value='striker',confidence=.95,evidence_frames=[12])
        self.assertEqual(project(answer,inp)['actors'][0]['claims']['role']['binding_status'],'rejected')
        c['evidence_frames']=[0];inp['panels'][0]['observations'][0]['track']='other'
        self.assertEqual(project(answer,inp)['actors'][0]['claims']['role']['binding_status'],'rejected')
    def test_duplicate_actor_and_missing_attributes_reject(self):
        inp,answer=self.fixture();answer['actors'].append(copy.deepcopy(answer['actors'][0]))
        with self.assertRaises(ValueError):project(answer,inp)
        inp,answer=self.fixture();del answer['actors'][0]['claims']['face_visibility']
        with self.assertRaises(ValueError):project(answer,inp)
    def test_bound_role_retains_exact_observation(self):
        inp,answer=self.fixture();answer['actors'][0]['claims']['role'].update(value='striker',confidence=.8,evidence_frames=[0])
        result=project(answer,inp)['actors'][0]['claims']['role']
        self.assertEqual(result['evidence'][0]['observation_id'],'o');self.assertFalse(result['calibrated'])
        self.assertEqual(result['usable_confidence'],.8)

if __name__=='__main__':unittest.main()
