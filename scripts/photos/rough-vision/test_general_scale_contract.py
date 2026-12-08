"""Counterexamples for one-scope inputs and fresh relational publication."""
import copy
import unittest

from general_scale_contract import bind_indexed_frames, scoped_input, prepare_result


def packet() -> dict:
    return {'asset':'a','source_version':'v1','source_sha256':'sha','binding_digest':'binding',
            'native_input_sha256':'native','scopes':[
                {'id':'video','start':0,'end':4,'frame_indices':[0,1]},
                {'id':'clip-0','start':0,'end':0,'frame_indices':[0]},
                {'id':'clip-1','start':4,'end':4,'frame_indices':[1]}],
            'panels':[{'frame_index':i,'sample':{'id':str(i),'frame_index':i},'observations':[]} for i in range(2)],
            'images':[{'file':'old-page.png','frames':[0,1]}], 'track_map':{},'tracking':{},
            'face_links':[],'audio_segments':[{'id':'early','start':0,'end':1},{'id':'late','start':3,'end':4}],
            'context':{},'coverage':{},'reuse':{'supported_pose_observations':0},
            'face_link_policy':'existing only','previous_ingest':{},'specialist_enrichment':{'results':{}}}


def unknown(scope: str) -> dict:
    c = {'value':'unknown','confidence':None,'evidence_frames':[],'reason':'not visible','uncertainty':'unknown'}
    return {'scopes':[{'id':scope,'description':copy.deepcopy(c),'objects_setting':copy.deepcopy(c),
                      'activity':copy.deepcopy(c),'audio_summary':{k:v for k,v in c.items() if k!='evidence_frames'} | {'evidence_segments':[]},
                      'actors':[],'coverage_caveat':'sampled only','reconciliation':{
                          'status':'insufficient_evidence','reason':'no independent support','evidence_frames':[]}}]}


class ScopeTests(unittest.TestCase):
    def test_identical_owned_scope_duplicates_preserve_the_bound_result(self):
        inp = scoped_input(packet(), 'clip-0')
        single = unknown('clip-0')
        repeated = {'scopes': single['scopes'] * 2}
        policy = {'version':1,'mode':'finite_saved_result_reuse','new_model_calls':0,'specialists':[]}
        result = prepare_result('test', inp, single, policy, {})
        self.assertEqual(prepare_result('test', inp, repeated, policy, {}), result)
        conflicting = copy.deepcopy(repeated)
        conflicting['scopes'][1] = {**conflicting['scopes'][1], 'coverage_caveat': 'different'}
        with self.assertRaisesRegex(ValueError, 'complete_scope_set'):
            prepare_result('test', inp, conflicting, policy, {})

    def test_chunk_excludes_other_views_audio_and_preserves_source(self):
        parent = packet();before=copy.deepcopy(parent)
        child = scoped_input(parent,'clip-0')
        self.assertEqual(child['images'],[])
        self.assertEqual([p['frame_index'] for p in child['panels']],[0])
        self.assertEqual([s['id'] for s in child['audio_segments']],['early'])
        self.assertEqual(parent,before)

    def test_summary_requires_all_terminal_owned_children(self):
        parent = packet()
        children = [{**{k:parent[k] for k in ('asset','source_version','source_sha256','binding_digest')},
                     'scope':f'clip-{i}','status':'failed','reason':'fixture'} for i in range(2)]
        self.assertEqual(len(scoped_input(parent,'video',children)['chunk_results']),2)
        for changed in (children[:1],children+[children[0]],
                        [children[0],{**children[1],'asset':'another'}],
                        [children[0],{**children[1],'status':'running'}],
                        [children[0],{**children[1],'status':'complete'}]):
            with self.assertRaises(ValueError):scoped_input(parent,'video',changed)

    def test_face_evidence_does_not_require_body_match_or_cross_the_scope(self):
        parent = packet()
        parent['scopes'][1]['retained_frame_indices'] = [0, 2]
        original = {'face_id':'original','frame_index':None,'evidence_scope':'original_video'}
        retained = {'face_id':'retained','frame_index':2,'evidence_scope':'retained_frame',
                    'observation_id':None,'track':None}
        other = {'face_id':'other','frame_index':1,'evidence_scope':'retained_frame'}
        parent['face_links'] = [original, retained, other]
        self.assertEqual(scoped_input(parent,'clip-0')['face_links'], [retained])
        children = [{**{k:parent[k] for k in ('asset','source_version','source_sha256','binding_digest')},
                     'scope':f'clip-{i}','status':'failed','reason':'fixture'} for i in range(2)]
        self.assertEqual(scoped_input(parent,'video',children)['face_links'], parent['face_links'])

    def test_fresh_result_has_no_fake_legacy_parent(self):
        child=scoped_input(packet(),'clip-0')
        policy={'version':1,'mode':'finite_saved_result_reuse','new_model_calls':0,'specialists':[]}
        result=prepare_result('operation',child,unknown('clip-0'),policy,{'request_sha256':'request'})
        self.assertEqual(result['parents'],[])
        self.assertEqual(result['results'][0]['parents'],[])
        self.assertEqual(result['results'][1]['parents'][0]['run'],'operation')
        self.assertEqual(result['new_model_calls'],1)
        self.assertEqual(result['chunks'][0]['extent_kind'],'sample_point')
        self.assertEqual(result['scope_id'],'clip-0')

    def test_unsupported_actor_cannot_reject_independent_scene_claims(self):
        child = scoped_input(packet(), 'clip-0')
        child['track_map'] = {'T1': 'track-a'}
        response = unknown('clip-0')
        claim = response['scopes'][0]['description']
        def actor(track):
            return {'track': track, 'roles': [], **{
                key: copy.deepcopy(claim) for key in ('appearance', 'activity', 'face_visibility')}}
        response['scopes'][0]['actors'] = [actor('T1'), actor('T99')]
        original = copy.deepcopy(response)
        policy = {'version':1,'mode':'finite_saved_result_reuse','new_model_calls':0,'specialists':[]}
        result = prepare_result('operation', child, response, policy, {})
        self.assertEqual(response, original)
        scoped = result['results'][0]['value']['scope']
        self.assertEqual([record['track'] for record in scoped['actors']], ['T1'])
        self.assertEqual(scoped['description']['value'], claim['value'])
        response['scopes'][0]['actors'].append(actor('T1'))
        result = prepare_result('operation', child, response, policy, {})
        self.assertEqual(result['results'][0]['value']['scope']['actors'], [])

    def test_other_scope_answer_is_rejected(self):
        child=scoped_input(packet(),'clip-0')
        with self.assertRaisesRegex(ValueError,'complete_scope_set'):
            prepare_result('op',child,unknown('clip-1'),{}, {})

    def test_saved_native_reply_recovers_without_changing_its_input(self):
        child = scoped_input(packet(), 'clip-0')
        child['reuse'].pop('supported_pose_observations')
        child['panels'][0]['observations'] = [{'xy': [[2, 3]], 'scores': [0.9]}]
        original = copy.deepcopy(child)
        policy = {'version': 1, 'mode': 'finite_saved_result_reuse',
                  'new_model_calls': 0, 'specialists': []}
        result = prepare_result('operation', child, unknown('clip-0'), policy, {})
        self.assertEqual(result['scope_id'], 'clip-0')
        self.assertEqual(child, original)

    def test_retained_frame_without_index_row_keeps_its_evidence(self):
        child = scoped_input(packet(), 'clip-0')
        policy = {'version':1,'mode':'finite_saved_result_reuse','new_model_calls':0,'specialists':[]}
        result = prepare_result('operation', child, unknown('clip-0'), policy, {})
        original = next(c.copy() for c in result['contexts'] if c['kind'] == 'saved_frame')
        bind_indexed_frames(result, {'0'})
        retained = next(c for c in result['contexts'] if c['kind']=='retained_frame_without_index_link')
        self.assertIsNone(retained['native_sample'])
        self.assertEqual(retained['reference'], original['reference'])
        self.assertNotEqual(retained['context_id'], original['context_id'])
        for saved in result['results']:
            self.assertNotIn(original['context_id'], saved['contexts'])
            self.assertIn(retained['context_id'], saved['contexts'])

    def test_echoed_sibling_is_never_published(self):
        child=scoped_input(packet(),'clip-0')
        answer={'scopes':unknown('clip-0')['scopes']+unknown('clip-1')['scopes']}
        original=copy.deepcopy(answer)
        policy={'version':1,'mode':'finite_saved_result_reuse','new_model_calls':0,'specialists':[]}
        result=prepare_result('operation',child,answer,policy,{})
        self.assertEqual(answer,original)
        self.assertEqual(result['scope_id'],'clip-0')
        self.assertEqual(len(result['chunks']),1)
        answer['scopes'].append({**answer['scopes'][0], 'coverage_caveat': 'conflicting copy'})
        with self.assertRaisesRegex(ValueError,'complete_scope_set'):
            prepare_result('operation',child,answer,policy,{})


if __name__=='__main__':
    unittest.main()
