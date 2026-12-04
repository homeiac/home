"""Counterexamples for free roles, scoped audio and source-bound confidence."""
import copy,unittest
from general_contract import project

def fixture():
 sample={'id':'s0','sha256':'a'*64,'time':1.,'pts':30,'time_base':'1/30','geometry':{'output':[100,100]}}
 inp={'asset':'asset','source_version':'v','source_sha256':'b'*64,'binding_digest':'c'*64,'track_map':{'T1':'native-track'},'face_links':[], 'face_link_policy':'candidate only','previous_ingest':{},'specialist_enrichment':{'kept':'unchanged'},'reuse':{'role_only_calls':0},'audio_segments':[{'id':'a0','start':.5,'end':1.5,'text':'I will explain this food'}], 'scopes':[{'id':'c0','start':0.,'end':2.,'frame_indices':[0]}],'panels':[{'frame_index':0,'sample':sample,'observations':[{'id':'o0','track':'T1'}]}]}
 unknown={'value':'unknown','confidence':None,'evidence_frames':[],'reason':'unassessed','uncertainty':'unknown'}
 answer={'scopes':[{'id':'c0',**{k:copy.deepcopy(unknown) for k in ('description','objects_setting','activity')},'audio_summary':{'value':'unknown','confidence':None,'evidence_segments':[],'reason':'none','uncertainty':'none'},'actors':[],'coverage_caveat':'sampled','reconciliation':{'status':'insufficient_evidence','reason':'unknown','evidence_frames':[]}}]}
 return inp,answer

class Binding(unittest.TestCase):
 def test_empty_reconciliation_withheld(self):
  inp,a=fixture();a['scopes'][0]['reconciliation']['status']='supported'
  r=project(a,inp)['scopes'][0]['reconciliation'];self.assertEqual(r['usable_status'],'insufficient_evidence');self.assertTrue(r['binding_errors'])
 def test_boolean_or_duplicate_frame_rejected(self):
  for frames in ([True],[0,0]):
   inp,a=fixture();a['scopes'][0]['reconciliation']['evidence_frames']=frames
   with self.assertRaises(ValueError):project(a,inp)
 def test_audio_outside_chunk_rejected(self):
  inp,a=fixture();inp['audio_segments'][0]['start']=3.;inp['audio_segments'][0]['end']=4.;a['scopes'][0]['audio_summary'].update(value='speech',confidence=.7,evidence_segments=['a0'])
  r=project(a,inp)['scopes'][0]['audio_summary'];self.assertIn('audio_scope_binding',r['binding_errors']);self.assertIsNone(r['usable_confidence'])
 def test_unknown_numeric_withheld_and_specialist_preserved(self):
  inp,a=fixture();a['scopes'][0]['description']['confidence']=.99;r=project(a,inp)
  self.assertIsNone(r['scopes'][0]['description']['usable_confidence']);self.assertEqual(r['specialist_enrichment'],inp['specialist_enrichment'])
 def test_role_requires_same_scope_visual_and_audio_support(self):
  inp,a=fixture();unknown=copy.deepcopy(a['scopes'][0]['description'])
  role={'value':'speaker_candidate','confidence':.7,'evidence_frames':[0],'reason':'gesture and aligned speech','uncertainty':'no diarization','basis':'audio_visual','evidence_segments':['a0']}
  a['scopes'][0]['actors']=[{'track':'T1','roles':[role],**{k:unknown for k in ('appearance','activity','face_visibility')}}]
  r=project(a,inp)['scopes'][0]['actors'][0]['roles'][0];self.assertEqual(r['speaker_association'],'unverified_candidate')
  role['evidence_segments']=[]
  r=project(a,inp)['scopes'][0]['actors'][0]['roles'][0];self.assertIn('role_evidence_basis',r['binding_errors']);self.assertIsNone(r['usable_confidence'])

if __name__=='__main__':unittest.main()
