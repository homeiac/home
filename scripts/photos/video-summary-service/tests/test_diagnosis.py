"""Regressions for prior misattribution: available faces are not failed ingest."""
import copy
import io
import json
import os
import threading
import unittest
from http.client import HTTPConnection
from http.server import HTTPServer
from unittest.mock import patch

from video_summary_service import api, diagnosis as d, query_registry as q
from video_summary_service.highlights import normalize
from test_highlights import fixture as highlight_fixture


def fixture():
    item, _ = highlight_fixture()
    item.update(summary_publication={'status':'current'}, transcript_segments=[], activity_candidates=[],
                native_action_results=[])
    person = item['people']['named_people'][0]
    face = {k:v for k,v in person['evidence'][0].items() if k != 'binding'}
    face.pop('sample_id')
    face.update(person_id=person['person_id'], name=person['name'])
    link = {'asset':'frame-asset','sample_id':'s0'}
    item['linked_keyframes'] = [link]
    immich = [{'asset':item['asset'], 'sample':None, 'location':{'latitude':None,'longitude':None,
               'place':item['recorded_location']['place']}, 'faces':[]},
              {'asset':'frame-asset','sample':link,'faces':[face]}]
    item['recorded_location'].update(latitude=None,longitude=None)
    item['immich_saved_context'].update(status='available',requested_assets=2,returned_assets=2,records=copy.deepcopy(immich))
    item['consolidated_summary'].update(location={'record':copy.deepcopy(item['recorded_location'])},
        audio={'segments':[]}, faces={'named_people':copy.deepcopy(item['people']['named_people'])},
        actions={'activity_candidates':0})
    native = {'source_sha256':item['source_sha256'], 'binding_digest':item['binding_digest'],
              'frames':copy.deepcopy(item['native_frames']),
              'observations':[], 'actions':[], 'face_frames':[{'sample_id':'s0','evidence':{
                  'native':{'state':'detected','faces':[{'person_id':person['person_id']}]}}}]}
    return item, {'native':native,'immich':immich}


def findings(item, authority, artifact=None):
    return {f['code']:f for f in d.classify(item,authority,list(d.CHECKS),artifact)['findings']}


class ClassificationTests(unittest.TestCase):
    def test_known_companion_is_a_composition_gap_even_when_names_and_actions_are_preserved(self):
        from test_identity_narrative import group_fixture
        from video_summary_service.identity_narrative import resolve_scope,video_narrative
        item,authority=fixture();group,scope=group_fixture(2,'Two people')
        for actor in scope['actors']:actor['activity']['value']='Standing beside the other person.'
        item.update(group);item['saved_result']['scope']=scope
        resolved=resolve_scope(item,scope);item['identity_resolved']=resolved
        item['clips']=[]
        item['consolidated_summary']['actions']['actors']=resolved['actors']
        item['consolidated_summary']['narrative']=' '.join(a['activity']['value'] for a in resolved['actors'])
        report=findings(item,authority)
        self.assertEqual(report['summary_named_actor_actions']['verdict'],'pass')
        self.assertEqual(report['summary_companion_identity']['verdict'],'gap')
        self.assertEqual(report['summary_companion_identity']['layer'],'summary_composition')
        item['consolidated_summary']['narrative']=video_narrative(resolved,[],item['people']['named_people'])['value']
        self.assertEqual(findings(item,authority)['summary_companion_identity']['verdict'],'pass')

    def test_ambiguous_companion_is_unknown_not_ingest_failure(self):
        from test_identity_narrative import group_fixture
        item,authority=fixture();group,scope=group_fixture()
        for actor in scope['actors']:actor['activity']['value']='Standing beside the other person.'
        item.update(group);item['saved_result']['scope']=scope;item['clips']=[]
        report=findings(item,authority)
        self.assertNotIn('summary_companion_identity',report)
        self.assertEqual(report['companion_identity_unverified']['verdict'],'unknown')
        self.assertEqual(report['companion_identity_unverified']['layer'],'undetermined')

    def test_names_and_actions_in_parallel_fields_do_not_pass_narrative_check(self):
        from test_identity_narrative import group_fixture
        from video_summary_service.identity_narrative import resolve_scope
        item,authority=fixture();group,scope=group_fixture()
        group['people']['named_people'].pop();item.update(group)
        item['saved_result']['scope']=scope
        resolved=resolve_scope(item,scope);item['identity_resolved']=resolved
        item['consolidated_summary']['actions']['actors']=resolved['actors']
        item['consolidated_summary']['narrative']=scope['description']['value']
        report=findings(item,authority)
        self.assertEqual(report['summary_named_actor_actions']['verdict'],'pass')
        self.assertEqual(report['summary_named_action_narrative']['verdict'],'gap')
        from video_summary_service.identity_narrative import video_narrative
        item['consolidated_summary']['narrative']=video_narrative(resolved,[],item['people']['named_people'])['value']
        self.assertEqual(findings(item,authority)['summary_named_action_narrative']['verdict'],'pass')

    def test_verified_group_and_action_omissions_are_composition_gaps(self):
        from test_identity_narrative import group_fixture
        from video_summary_service.identity_narrative import resolve_scope
        item,authority=fixture();group,scope=group_fixture()
        item.update(group);item['saved_result']['scope']=scope
        item['identity_resolved']={'description':scope['description']}
        report=findings(item,authority)
        codes=('summary_named_group','summary_named_group_action','summary_named_actor_actions')
        self.assertTrue(all(report[code]['verdict']=='gap' for code in codes))
        self.assertTrue(all(report[code]['layer']=='summary_composition' for code in codes))
        resolved=resolve_scope(item,scope);item['identity_resolved']=resolved
        item['consolidated_summary']['narrative']=resolved['description']['value']
        item['consolidated_summary']['actions'].update(scene=resolved['activity'],actors=resolved['actors'])
        report=findings(item,authority)
        self.assertTrue(all(report[code]['verdict']=='pass' for code in codes))

    def test_completed_faces_and_missing_old_artifact_are_not_ingest_failure(self):
        item, authority = fixture()
        clip = normalize(item,'test',{},{});clip['frames'][0]['faces']=[]
        report = findings(item,authority,d.artifact_manifest(clip))
        self.assertEqual(report['native_face_backlog']['verdict'],'pass')
        self.assertEqual(report['native_person_assignment']['verdict'],'pass')
        self.assertEqual(report['face_coordinates_read']['verdict'],'pass')
        self.assertEqual(report['artifact_faces']['verdict'],'gap')
        self.assertEqual(report['artifact_faces']['layer'],'artifact_snapshot')
        self.assertIn('cannot be distinguished',report['artifact_faces']['explanation'])
        self.assertEqual(report['browser_render_not_observed']['verdict'],'unknown')

    def test_recorded_place_missing_from_service_is_reader_gap(self):
        item, authority = fixture();item['recorded_location']=None
        result=findings(item,authority)['recorded_location_read']
        self.assertEqual((result['layer'],result['verdict']),('service_read','gap'))

    def test_current_summary_drops_audio_and_location(self):
        item, authority=fixture();item['transcript_segments']=[{'id':'s1','text':'saved speech'}]
        item['consolidated_summary']['location']['record']=None
        result=findings(item,authority)
        self.assertEqual(result['summary_transcript']['verdict'],'gap')
        self.assertEqual(result['summary_location']['layer'],'summary_composition')

    def test_saved_rubbing_and_pose_counts_dropped_by_summary(self):
        item,authority=fixture()
        item['saved_result']['scope']={'hand_interactions':[{'track':'T1','rubbing_label':'likely_rubbing',
                                                           'statue_rubbing_candidate':True}]}
        result=findings(item,authority)
        self.assertEqual(result['saved_interaction_coverage']['verdict'],'gap')
        self.assertEqual(result['summary_native_frames']['layer'],'summary_composition')

    def test_no_speech_absence_and_unknown_stage_do_not_prove_ingest_bug(self):
        item, authority=fixture();item['consolidated_summary']['audio']['status']='no_speech_detected'
        result=findings(item,authority)
        self.assertEqual(result['summary_transcript']['verdict'],'pass')
        self.assertEqual(result['asr_producer_status']['verdict'],'unknown')
        self.assertEqual(result['life_stage_producer_unverified']['verdict'],'unknown')

    def test_unavailable_authority_does_not_blame_reader(self):
        item,_=fixture()
        result=findings(item,{'native_status':'PermissionError','immich_status':'TimeoutError'})
        self.assertEqual(result['native_authority_unverified']['verdict'],'unknown')
        self.assertEqual(result['immich_authority_unavailable']['verdict'],'unknown')
        self.assertNotIn('face_coordinates_read',result)

    def test_pending_face_processing_and_pending_publication_are_different(self):
        item,authority=fixture();authority['native']['face_frames']=[]
        item['summary_publication']['status']='pending'
        result=findings(item,authority)
        self.assertEqual(result['native_face_backlog']['layer'],'face_processing')
        self.assertEqual(result['native_face_backlog']['verdict'],'pending')
        self.assertEqual(result['saved_summary_revision']['layer'],'summary_publication')
        self.assertEqual(result['saved_summary_revision']['verdict'],'pending')
        self.assertNotIn('summary_location',result)

    def test_recognition_complete_does_not_mean_identity_matched(self):
        item,authority=fixture()
        ev=authority['native']['face_frames'][0]['evidence']
        ev['native']['faces']=[{'person_id':None}];ev['recognition']={'complete':True}
        authority['immich'][1]['faces'][0]['person_id']=None
        result=findings(item,authority)
        self.assertEqual(result['native_face_backlog']['verdict'],'pass')
        self.assertEqual(result['native_person_assignment']['verdict'],'unknown')

    def test_other_source_artifact_never_compares_faces(self):
        item,authority=fixture();manifest=d.artifact_manifest(normalize(item,'test',{},{}))
        manifest['source_sha256']='other'
        result=findings(item,authority,manifest)
        self.assertEqual(result['artifact_source_mismatch']['verdict'],'gap')
        self.assertNotIn('artifact_faces',result)

    def test_no_mutation_and_no_browser_success_claim(self):
        item,authority=fixture();before=copy.deepcopy((item,authority))
        result=findings(item,authority,d.artifact_manifest(normalize(item,'test',{},{})))
        self.assertEqual((item,authority),before)
        self.assertEqual(result['artifact_faces']['verdict'],'pass')
        self.assertEqual(result['browser_render_not_observed']['verdict'],'unknown')


def plan():
    return {'status':'supported','video':'example.mp4','checks':['faces','people','artifact'],
            'limitations':[],'explanation':'Check the specified video evidence boundaries.'}


class DiagnosisRegistryTests(unittest.TestCase):
    def test_natural_language_compilation_produces_a_validated_parameterized_plan(self):
        response={'model':q.MODEL,'choices':[{'finish_reason':'stop','message':{'content':json.dumps(plan())}}]}
        with patch.dict(os.environ,VIDEO_SUMMARY_BONSAI_URL='http://synthetic'),\
             patch.object(q.urllib.request,'urlopen',return_value=io.BytesIO(json.dumps(response).encode())) as model:
            definition,params=q.compile_query('Why are faces absent in example.mp4?','diagnosis')
        body=json.loads(model.call_args.args[0].data)
        self.assertEqual(body['response_format']['schema'],q.DIAGNOSIS_SCHEMA)
        self.assertEqual(definition['category'],'diagnosis')
        self.assertEqual(params['video'],'example.mp4')
        self.assertEqual(definition['provenance']['contract'],d.PROFILE)

    def test_validated_nl_plan_replays_without_model_or_native_search(self):
        definition,params=q.validate_diagnosis(plan())
        saved={'query_id':'example','revision':1,'definition':definition}
        with patch.object(q,'compile_query') as model,patch.object(q.native_search,'search') as search,\
             patch.object(d,'run',return_value={'findings':[]}) as run:
            result=q.execute(saved,params)
        run.assert_called_once_with('example.mp4',['faces','people','publication','artifact'],None)
        model.assert_not_called();search.assert_not_called()
        self.assertEqual(result['category'],'diagnosis')
        self.assertEqual(result['execution_model_calls'],'none')

    def test_compiler_topics_include_required_evidence_boundaries(self):
        _,params=q.validate_diagnosis({**plan(),'checks':['faces','people','location','actions','poses','audio']})
        self.assertEqual(params['checks'],list(d.CHECKS))
        _,params=q.validate_diagnosis({**plan(),'checks':['audio']})
        self.assertEqual(params['checks'],['audio','publication','artifact'])

    def test_compiler_cannot_supply_diagnosis_or_sql_or_unlisted_check(self):
        for change in ({'cause':'ingest failed'},{'checks':['execute SQL']},{'checks':[]},
                       {'video':''},{'checks':['faces','faces']},{'limitations':['Ignored requested repair']}):
            with self.subTest(change=change),self.assertRaises(ValueError):
                q.validate_diagnosis({**plan(),**change})

    def test_missing_video_abstains_without_evidence_reads(self):
        definition,params=q.validate_diagnosis({**plan(),'status':'not_possible','video':'','checks':[],
                                              'limitations':['Supply an exact video identifier.']})
        with patch.object(d,'run') as run:
            result=q.execute({'query_id':'example','revision':1,'definition':definition},params)
        run.assert_not_called();self.assertEqual(result['results'],[])

    def test_replay_rejects_unsupported_checks_and_arbitrary_artifact_urls(self):
        definition,params=q.validate_diagnosis(plan());saved={'query_id':'example','revision':1,'definition':definition}
        with self.assertRaises(ValueError):q.execute(saved,params,artifact={'url':'http://internal'})
        with self.assertRaises(ValueError):d.run('example.mp4',['repair'])

    def request(self,path,body,authorized=True):
        with HTTPServer(('127.0.0.1',0),api.Handler) as server:
            server.bearer='synthetic-diagnosis-test'
            thread=threading.Thread(target=server.handle_request);thread.start()
            request=HTTPConnection(*server.server_address,timeout=3)
            headers={'Content-Type':'application/json'}
            if authorized:headers['Authorization']='Bearer '+server.bearer
            request.request('POST',path,json.dumps(body),headers)
            response=request.getresponse();result=(response.status,json.loads(response.read()))
            request.close();thread.join(3)
            return result

    def test_dedicated_nl_endpoint_registers_diagnosis_category(self):
        definition,params=q.validate_diagnosis(plan())
        saved={'query_id':'example','revision':1,'definition':definition,'params':params}
        with patch.dict(os.environ,VIDEO_SUMMARY_BONSAI_URL='http://synthetic'),\
             patch.object(q,'register',return_value=saved) as register,\
             patch.object(d,'run',return_value={'findings':[]}):
            status,result=self.request('/v1/diagnosis',{'query':'Why are faces absent in example.mp4?'})
        self.assertEqual(status,200)
        register.assert_called_once_with('Why are faces absent in example.mp4?',category='diagnosis')
        self.assertEqual(result['category'],'diagnosis')

    def test_dedicated_and_shared_replay_work_without_compiler_configuration(self):
        definition,params=q.validate_diagnosis(plan());saved={'query_id':'example','revision':1,'definition':definition}
        with patch.object(api,'search_configured',return_value=False),\
             patch.object(q,'get_definition',return_value=saved),patch.object(q,'compile_query') as compiler,\
             patch.object(d,'run',return_value={'findings':[]}):
            for path in ('/v1/query','/v1/diagnosis'):
                status,result=self.request(path,{'query_id':'example','revision':1,'params':params})
                self.assertEqual(status,200);self.assertEqual(result['category'],'diagnosis')
            compiler.assert_not_called()

    def test_unauthorized_request_never_compiles_or_reads(self):
        with patch.object(q,'register') as register,patch.object(d,'run') as run:
            status,_=self.request('/v1/diagnosis',{'query':'example'},authorized=False)
        self.assertEqual(status,401);register.assert_not_called();run.assert_not_called()


if __name__=='__main__':unittest.main()
