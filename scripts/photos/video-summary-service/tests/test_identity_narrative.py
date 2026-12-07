"""Names require exact retained-frame identity evidence, never mere co-presence."""
import copy
import unittest
from video_summary_service.identity_narrative import resolve_scope
from video_summary_service.reader import consolidate


def fixture():
    geometry={'output':[100,100]}
    scope={'frame_indices':[0,1], 'actors':[{'track':'T1'}],
           'description':{'value':'A person stands beside a statue. The person smiles.','evidence_frames':[0,1]},
           'activity':{'value':'The person touches the statue.','evidence_frames':[0,1]},
           'hand_interactions':[{'track':'T1','object_track':'T2','summary':"Likely rubbing the statue's belly."}]}
    item={'source_sha256':'source','native_frames':[],
          'saved_preparation':{'panels':[]},'people':{'named_people':[{'name':'Example','person_id':'p','evidence':[]}]}}
    for i in range(2):
        sample={'id':f's{i}','sha256':f'h{i}','geometry':geometry}
        item['native_frames'].append({'sample':f's{i}','frame_digest':f'h{i}',
                                      'metadata':{**sample,'source_sha256':'source'}})
        item['saved_preparation']['panels'].append({'frame_index':i,'sample':sample,
             'observations':[{'track':'T1','box':[0,0,40,90]},{'track':'T2','box':[45,0,95,90]}]})
        item['people']['named_people'][0]['evidence'].append({
            'binding':'source_current_immich_keyframe','sample_id':f's{i}',
            'image_size':[100,100],'box':[10,10,20,20],'face_id':f'f{i}'})
    return item,scope


class IdentityNarrativeTests(unittest.TestCase):
    def test_scene_name_does_not_replace_an_object_person(self):
        item,scope=fixture()
        scope['description']['value']='The person holds a photo of a woman.'
        self.assertEqual(resolve_scope(item,scope)['description']['value'],'Example holds a photo of a woman.')

    def test_scene_cannot_name_an_unbound_person_in_another_frame(self):
        item,scope=fixture()
        item['saved_preparation']['panels'][1]['observations'][0]['track']='T9'
        item['people']['named_people'][0]['evidence']=item['people']['named_people'][0]['evidence'][:1]
        scope['description']['value']='A person appears in both views.'
        self.assertEqual(resolve_scope(item,scope)['description'],scope['description'])

    def test_actor_name_does_not_replace_another_participant(self):
        item,scope=fixture()
        scope['actors'][0]['activity']={'value':'The person hugs a woman.','evidence_frames':[0,1]}
        result=resolve_scope(item,scope)
        self.assertEqual(result['actors'][0]['activity']['value'],'Example hugs a woman.')
        scope['actors'][0]['activity']['value']='Smiles at a man.'
        self.assertEqual(resolve_scope(item,scope)['actors'][0]['activity']['value'],'Smiles at a man.')
    def test_standard_consolidation_updates_overall_and_chunk_summaries(self):
        item,scope=fixture()
        scope['id']='video'
        item.update({'asset':'asset','saved_result':{'scope':scope},
                     'summary':scope['description']['value'],
                     'clips':[{'scope':{**copy.deepcopy(scope),'id':'clip'}}],
                     'native_face_links':[],'activity_candidates':[],
                     'native_action_results':[],'current_specialist_enrichment':[],
                     'recorded_location':None,'location_status':'unknown','native_observations':[]})
        item['saved_preparation']['status']='verified'
        scope['hand_interactions'][0].update(rubbing_label='likely_rubbing',statue_rubbing_candidate=True)
        consolidate([item]);consolidate([item])
        self.assertTrue(item['summary'].startswith('Example stands'))
        self.assertEqual(item['summary'].count('Example is likely rubbing'),1)
        self.assertEqual(item['consolidated_summary']['narrative'],item['summary'])
        self.assertTrue(item['clips'][0]['identity_resolved']['description']['value'].startswith('Example stands'))
        self.assertTrue(item['saved_result']['scope']['description']['value'].startswith('A person'))

    def test_terse_bonsai_caption_without_an_article(self):
        item,scope=fixture()
        scope['description']['value']='Man with glasses takes a selfie.'
        self.assertEqual(resolve_scope(item,scope)['description']['value'],'Example with glasses takes a selfie.')

    def test_named_narrative_action_and_interaction_preserve_raw_model(self):
        item,scope=fixture();before=copy.deepcopy(scope)
        value=resolve_scope(item,scope)
        self.assertEqual(value['description']['value'],'Example stands beside a statue. Example smiles.')
        self.assertEqual(value['activity']['value'],'Example touches the statue.')
        self.assertEqual(value['hand_interactions'][0]['summary'],"Example is likely rubbing the statue's belly.")
        self.assertEqual(value['actor_identities']['T1']['person_id'],'p')
        self.assertEqual(value['description']['original_value'],before['description']['value'])
        self.assertEqual(scope,before)

    def test_original_video_membership_does_not_identify_actor(self):
        item,scope=fixture()
        for e in item['people']['named_people'][0]['evidence']:e['binding']='original_immich_asset'
        self.assertEqual(resolve_scope(item,scope)['description'],scope['description'])

    def test_changed_source_geometry_or_face_binding_is_withheld(self):
        for case in ('source','hash','geometry','sample','extent'):
            item,scope=fixture()
            for frame in item['native_frames']:
                if case=='source':frame['metadata']['source_sha256']='other'
                if case=='hash':frame['frame_digest']='other'
                if case=='geometry':frame['metadata']['geometry']={'output':[200,200]}
            for face in item['people']['named_people'][0]['evidence']:
                if case=='sample':face['sample_id']='other'
                if case=='extent':face['image_size']=[200,200]
            with self.subTest(case=case):self.assertEqual(resolve_scope(item,scope)['description'],scope['description'])

    def test_two_people_do_not_get_one_name_applied_to_scene(self):
        item,scope=fixture()
        for panel in item['saved_preparation']['panels']:
            panel['observations'].append({'track':'T3','box':[50,0,90,90]})
        self.assertEqual(resolve_scope(item,scope)['description'],scope['description'])

    def test_conflicting_names_on_track_are_not_propagated(self):
        item,scope=fixture()
        second=copy.deepcopy(item['people']['named_people'][0]);second.update(name='Another',person_id='q')
        item['people']['named_people'].append(second)
        result=resolve_scope(item,scope)
        self.assertEqual(result['description'],scope['description'])
        self.assertEqual(result['actor_identities'],{})
        self.assertNotIn('actor_name',result['hand_interactions'][0])

    def test_overlapping_bodies_do_not_establish_identity(self):
        item,scope=fixture()
        for panel in item['saved_preparation']['panels']:
            panel['observations'].append({'track':'T3','box':[0,0,45,95]})
        self.assertEqual(resolve_scope(item,scope)['actor_identities'],{})


if __name__=='__main__':unittest.main()
