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


def group_fixture(size=3, subject='Three people'):
    item,scope=fixture()
    scope.update(hand_interactions=[],actors=[])
    scope['description']={'value':subject+' stand together. A person walks in the background.', 'evidence_frames':[0,1]}
    scope['activity']={'value':subject+' wave to the camera.', 'evidence_frames':[0,1]}
    item['people']['named_people']=[]
    for panel in item['saved_preparation']['panels']:
        panel['sample']['geometry']={'output':[size*50,100]}
        panel['observations']=[]
    for index in range(size):
        person={'name':f'Name{index:02d}','person_id':f'p{index}','evidence':[]}
        for frame,panel in enumerate(item['saved_preparation']['panels']):
            # Tracks deliberately change between frames; only identities bind the group.
            track=f'T{frame}-{index}'
            panel['observations'].append({'track':track,'box':[index*50,0,index*50+40,90]})
            person['evidence'].append({'binding':'source_current_immich_keyframe','sample_id':f's{frame}',
                'image_size':[size*50,100],'box':[index*50+10,10,index*50+20,20],'face_id':f'f{frame}-{index}'})
            scope['actors'].append({'track':track,'activity':{'value':'Waving to the camera.', 'evidence_frames':[frame]}})
        item['people']['named_people'].append(person)
    for frame in item['native_frames']:frame['metadata']['geometry']={'output':[size*50,100]}
    return item,scope


class IdentityNarrativeTests(unittest.TestCase):
    def test_companion_names_are_resolved_in_both_directions_without_changing_raw_actions(self):
        item,scope=group_fixture(2,'Two people')
        for actor in scope['actors']:
            actor['activity']['value']='Standing beside the other person and posing toward the camera.'
        before=copy.deepcopy(scope)
        result=resolve_scope(item,scope)
        actions=result['narrative']['actor_actions']
        self.assertEqual({a['value'] for a in actions},{
            'Name00: Standing beside Name01 and posing toward the camera.',
            'Name01: Standing beside Name00 and posing toward the camera.'})
        self.assertNotIn('other person',result['narrative']['value'])
        for action in actions:
            self.assertIn('other person',action['original_value'])
            self.assertNotEqual(action['person_id'],action['companion_identity']['person_id'])
            self.assertEqual(action['evidence_frames'],action['companion_identity']['evidence_frames'])
        self.assertEqual(scope,before)
        self.assertTrue(all('other person' in a['activity']['value'] for a in result['actors']))

    def test_companion_reference_requires_complete_matching_frame_evidence(self):
        from video_summary_service.identity_narrative import actor_narrative
        for case in ('third_person','missing_name','uncited_frame','different_sample','conflict','withheld','no_group','other_clip'):
            item,scope=group_fixture(3 if case=='third_person' else 2,
                                     'Three people' if case=='third_person' else 'Two people')
            for actor in scope['actors']:
                actor['activity']['value']='Standing beside the other person.'
            if case=='missing_name':item['people']['named_people'].pop()
            result=resolve_scope(item,scope)
            for field in ('description','activity'):
                claim=result[field]
                if case=='uncited_frame':claim['identity_group']['evidence_frames']=[]
                elif case=='different_sample':
                    for e in claim['identity_evidence']:
                        if e['person_id']=='p1':e['sample_id']='wrong'
                elif case=='conflict':claim['identity_evidence'].append({**claim['identity_evidence'][0],'person_id':'conflict'})
                elif case=='withheld':claim['usable_confidence']=None
                elif case=='no_group':claim.pop('identity_group',None)
                elif case=='other_clip':claim['identity_group']['evidence_frames']=[12,13]
            with self.subTest(case=case):
                actions=actor_narrative(result)['actor_actions']
                self.assertTrue(actions)
                self.assertTrue(all('other person' in a['value'] and 'companion_identity' not in a for a in actions))

    def test_partly_named_group_keeps_each_verified_actor_action_in_narrative(self):
        item,scope=group_fixture()
        item['people']['named_people'].pop()
        scope['objects_setting']={'value':'A grassy field with trees and a trophy.'}
        before=copy.deepcopy(scope)
        result=resolve_scope(item,scope)
        self.assertEqual(result['description']['value'],scope['description']['value'])
        text=result['narrative']['value']
        self.assertIn('Name00: Waving to the camera.',text)
        self.assertIn('Name01: Waving to the camera.',text)
        self.assertIn('Another participant: Waving to the camera.',text)
        self.assertIn('A grassy field with trees and a trophy.',text)
        self.assertNotIn('Three people',text)
        self.assertNotIn('Name02',text)
        self.assertEqual(text.count('Name00: Waving to the camera.'),1)
        self.assertEqual(scope,before)

    def test_camera_switches_keep_different_named_actions_without_shared_frame(self):
        item,scope=group_fixture(2,'Two people')
        for frame,panel in enumerate(item['saved_preparation']['panels']):
            panel['observations']=[panel['observations'][frame]]
        for frame,person in enumerate(item['people']['named_people']):
            person['evidence']=[person['evidence'][frame]]
        scope['description']={'value':'A living room. A person stands and a person reclines.', 'evidence_frames':[0,1]}
        scope['objects_setting']={'value':'A living room with a fireplace and sofa.'}
        scope['actors']=[
            {'track':'T0-0','activity':{'value':'Standing and looking at a phone.','evidence_frames':[0]}},
            {'track':'T1-1','activity':{'value':'Reclining on a sofa and looking at a phone.','evidence_frames':[1]}}]
        text=resolve_scope(item,scope)['narrative']['value']
        self.assertIn('Name00: Standing and looking at a phone.',text)
        self.assertIn('Name01: Reclining on a sofa and looking at a phone.',text)
        self.assertNotIn('A person',text)
        self.assertNotIn('together',text)

    def test_narrative_never_names_unbound_or_review_withheld_actions(self):
        for case in ('missing_frame','review','binding','original_asset','conflict'):
            item,scope=group_fixture(2,'Two people')
            scope['actors']=scope['actors'][:1]
            action=scope['actors'][0]['activity']
            if case=='missing_frame':action['evidence_frames']=[0,1]
            elif case=='review':action['usable_confidence']=None
            elif case=='binding':action['binding_errors']=['withheld']
            elif case=='original_asset':
                for person in item['people']['named_people']:
                    for face in person['evidence']:face['binding']='original_immich_asset'
            else:
                other=copy.deepcopy(item['people']['named_people'][0]);other.update(person_id='other',name='Other')
                item['people']['named_people'].append(other)
            with self.subTest(case=case):
                narrative=resolve_scope(item,scope)['narrative']
                self.assertFalse(narrative.get('actor_actions'))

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
        self.assertEqual(resolve_scope(item,scope)['actors'][0]['activity']['value'],'Example: Smiles at a man.')

    def test_groups_of_any_size_and_shared_actions_use_verified_members(self):
        for size,subject in ((2,'Two people'),(3,'Three people'),(7,'The seven people'),(25,'25 people'),(25,'The people')):
            with self.subTest(size=size,subject=subject):
                item,scope=group_fixture(size,subject);before=copy.deepcopy(scope)
                resolved=resolve_scope(item,scope)
                names=[p['name'] for p in item['people']['named_people']]
                for key in ('description','activity'):
                    self.assertEqual([p['name'] for p in resolved[key]['identity_group']['people']],names)
                    self.assertEqual(resolved[key]['original_value'],scope[key]['value'])
                self.assertTrue(resolved['description']['value'].endswith('A person walks in the background.'))
                self.assertEqual(resolved['actors'][0]['activity']['value'],'Name00: Waving to the camera.')
                self.assertEqual(scope,before)

    def test_group_does_not_guess_missing_conflicting_or_changing_members(self):
        for case in ('missing','conflict','changed_group','count','bad_claim','bad_source','overlap'):
            item,scope=group_fixture()
            if case=='missing':item['people']['named_people'][0]['evidence'].pop()
            elif case=='conflict':
                other=copy.deepcopy(item['people']['named_people'][0]);other.update(person_id='different',name='Other')
                item['people']['named_people'].append(other)
            elif case=='changed_group':
                old=item['people']['named_people'][0];other=copy.deepcopy(old)
                other.update(person_id='different',name='Other',evidence=[old['evidence'].pop()])
                item['people']['named_people'].append(other)
            elif case=='count':scope['description']['value']='Two people stand together.'
            elif case=='bad_claim':scope['description']['binding_errors']=['invalid']
            elif case=='bad_source':item['native_frames'][1]['metadata']['source_sha256']='changed'
            else:item['saved_preparation']['panels'][1]['observations'][1]['box']=[0,0,140,90]
            with self.subTest(case=case):self.assertEqual(resolve_scope(item,scope)['description'],scope['description'])

    def test_actor_action_requires_identity_in_every_cited_frame(self):
        item,scope=group_fixture()
        scope['actors'][0]['activity']['evidence_frames']=[0,1]
        self.assertEqual(resolve_scope(item,scope)['actors'][0]['activity'],scope['actors'][0]['activity'])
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
