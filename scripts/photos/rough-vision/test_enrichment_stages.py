"""Source, policy, time-scope and JSONB counterexamples for finite stage composition."""
import copy
import unittest
from enrichment_stages import decide,digest,gather,json_equal,project,specialize

def fixture():
    identity={'asset':'a','source_version':'v','source_sha256':'s','binding_digest':'b'}
    ev={**identity,'schema':'rough-visibility-luna-1','reviewed_role_candidates':True,
        'coverage':{'sample_seconds':[1.]},'candidates':[{'role_candidate':'batter','seconds':1.}],
        'model_request':'model','false_clear_risks':[]}
    row={**identity,'digest':'d','evidence':ev}
    scopes=[{'id':'video','start':0.,'end':9.},{'id':'early','start':0.,'end':2.},{'id':'late','start':3.,'end':9.}]
    inp={**identity,'scopes':scopes,'context':{},'previous_ingest':{},'face_links':[],'track_map':{},'panels':[],
         'specialist_enrichment':{'results':{'reviewed_current':[row]}},'coverage':{},'reuse':{'supported_pose_observations':1}}
    query={'source_current':True,'run':'g','projection_sha256':'p','usable_result':{**identity,'schema':'generic-rough-v1','scopes':copy.deepcopy(scopes)}}
    policy={'version':1,'mode':'finite_saved_result_reuse','new_model_calls':0,'specialists':[{'digest':'d','capability':'cricket_role_candidates','schema':ev['schema'],'evidence_digest':digest(ev)}]}
    return inp,query,policy

class StagesTest(unittest.TestCase):
    def test_scope_and_additivity(self):
        inp,q,p=fixture();before=copy.deepcopy(q);result=project(inp,q,p)
        self.assertEqual([d['disposition'] for d in result['decisions']],['compatible_reuse','compatible_reuse','withheld_incompatible'])
        self.assertEqual([s['scope'] for s in result['specific_enrichment']],['video','early']);self.assertEqual(q,before)
        states={s['id']:s['state'] for s in result['stages']}
        self.assertEqual(states['source'],'verified');self.assertEqual(states['frames'],'completed')
        self.assertEqual(states['pose'],'reused');self.assertEqual(states['tracking'],'reused')
    def test_changed_source_cannot_reuse(self):
        inp,q,p=fixture();inp['specialist_enrichment']['results']['reviewed_current'][0]['source_sha256']='wrong'
        self.assertTrue(all(not d['selected'] for d in project(inp,q,p)['decisions']))
    def test_changed_model_or_evidence_withheld(self):
        inp,q,p=fixture();inp['specialist_enrichment']['results']['reviewed_current'][0]['evidence']['model_request']='different'
        self.assertTrue(all(not d['selected'] for d in project(inp,q,p)['decisions']))
    def test_missing_registry_does_not_dispatch(self):
        inp,q,p=fixture();p['specialists']=[]
        result=project(inp,q,p);self.assertEqual(result['new_model_calls'],0);self.assertEqual(result['specific_enrichment'],[])
    def test_stale_generic_rejected(self):
        inp,q,p=fixture();q['source_current']=False
        with self.assertRaisesRegex(ValueError,'stale_generic_source'):project(inp,q,p)
    def test_changed_generic_scope_rejected(self):
        inp,q,p=fixture();q['usable_result']['scopes'][1]['end']=100.
        with self.assertRaisesRegex(ValueError,'generic_scope_binding'):project(inp,q,p)
    def test_unknown_action_does_not_block(self):
        inp,q,p=fixture();result=project(inp,q,p)
        self.assertEqual(next(s['state'] for s in result['stages'] if s['id']=='actions'),'unavailable')
        self.assertEqual(result['generic']['state'],'reused')
    def test_need_is_explicit_generic_capability_gap(self):
        inp,q,p=fixture()
        result=project(inp,q,p)
        self.assertTrue(all('generic_schema_capability_gap' in d['needs'][0]['need_basis'] for d in result['decisions']))
        q['usable_result']['schema']='other-profile'
        with self.assertRaisesRegex(ValueError,'unsupported_generic_profile'):project(inp,q,p)
    def test_jsonb_numbers_not_booleans(self):
        self.assertTrue(json_equal({'x':[-0.,1]},{'x':[0,1.]}));self.assertFalse(json_equal({'x':False},{'x':0}))

if __name__=='__main__':unittest.main()
