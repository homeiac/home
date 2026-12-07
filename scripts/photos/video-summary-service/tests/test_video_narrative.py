"""A names-first summary must reuse saved chunk actions without assigning others."""
import copy
import unittest
from video_summary_service.identity_narrative import resolve_scope,video_narrative
from test_identity_narrative import group_fixture


class VideoNarrativeTests(unittest.TestCase):
    def setup_scene(self):
        item,chunk=group_fixture(3)
        chunk['actors']=[a for a in chunk['actors'] if not a['track'].endswith('-2')]
        whole=copy.deepcopy(chunk);whole['actors']=[]
        whole['description']={'value':'Two people are in an indoor scene.'}
        whole['objects_setting']={'value':'A room with colourful lights.'}
        return item,resolve_scope(item,whole),resolve_scope(item,chunk)

    def test_three_names_and_bound_chunk_actions_replace_generic_whole_video_prose(self):
        item,whole,chunk=self.setup_scene();before=copy.deepcopy((whole,chunk))
        result=video_narrative(whole,[{'window':'clip-1','identity_resolved':chunk}],item['people']['named_people'])
        for name in ('Name00','Name01','Name02'):self.assertIn(name,result['value'])
        self.assertIn('Name00: Waving to the camera.',result['value'])
        self.assertIn('Name01: Waving to the camera.',result['value'])
        self.assertNotIn('Name02: Waving',result['value'])
        self.assertNotIn('Two people',result['value'])
        self.assertEqual(result['original_description']['value'],'Two people are in an indoor scene.')
        self.assertEqual([p['name'] for p in result['people_without_individually_bound_actions']],['Name02'])
        self.assertTrue(all(a['source_scope']=='clip-1' for a in result['actor_actions']))
        self.assertEqual((whole,chunk),before)

    def test_no_bound_actions_still_names_people_without_inventing_actions(self):
        item,whole,_=self.setup_scene()
        result=video_narrative(whole,[],item['people']['named_people'])
        self.assertIn('Name00, Name01, and Name02 appear in this video.',result['value'])
        self.assertEqual(result['actor_actions'],[])
        self.assertEqual(len(result['people_without_individually_bound_actions']),3)

    def test_duplicate_actions_and_unknown_person_links_are_not_added(self):
        item,whole,chunk=self.setup_scene()
        people=item['people']['named_people'][:1]
        result=video_narrative(whole,[{'window':'a','identity_resolved':chunk},{'window':'b','identity_resolved':chunk}],people)
        self.assertEqual(len(result['actor_actions']),1)
        self.assertNotIn('Name01',result['value'])

    def test_no_identities_preserves_the_saved_generic_description(self):
        _,whole,_=self.setup_scene()
        self.assertEqual(video_narrative(whole,[],[])['value'],'Two people are in an indoor scene.')
