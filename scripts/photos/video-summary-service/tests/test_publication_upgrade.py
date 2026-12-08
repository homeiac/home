"""Derived migration must exactly equal fresh composition and retain input fences."""
import copy
import unittest
from unittest.mock import patch
from video_summary_service import identity_narrative,publications as p,publication_upgrade as u,reader
from test_publications import item,Database
from test_identity_narrative import group_fixture


def old_payload(source):
    old=copy.deepcopy(source)
    with patch.object(identity_narrative,'video_narrative',side_effect=lambda r,c,p:identity_narrative.actor_narrative(r)):
        reader.consolidate([old])
    payload=p.output(old)
    return payload


class UpgradeTests(unittest.TestCase):
    def test_saved_companion_upgrade_matches_fresh_composition(self):
        source=item();group,scope=group_fixture(2,'Two people');source.update(group)
        for actor in scope['actors']:actor['activity']['value']='Standing beside the other person.'
        source['saved_preparation']['status']='verified';source['saved_result']={'scope':scope}
        source['clips']=[{'run':'child','window':'chunk','receipt_sha256':'receipt','scope':{**copy.deepcopy(scope),'id':'chunk'}}]
        with patch.object(identity_narrative,'named_companion',side_effect=lambda action,scope:action):
            old=copy.deepcopy(source);reader.consolidate([old]);old=p.output(old)
        self.assertIn('other person',old['summary'])
        upgraded=u.upgrade_payload(old)
        self.assertIn('Name00: Standing beside Name01.',upgraded['summary'])
        self.assertIn('Name01: Standing beside Name00.',upgraded['summary'])
        self.assertNotIn('other person',upgraded['summary'])
        fresh=copy.deepcopy(source);reader.consolidate([fresh])
        self.assertEqual(upgraded,p.output(fresh))

    def source(self):
        source=item();group,scope=group_fixture()
        group['people']['named_people'].pop();source.update(group)
        source['saved_preparation']['status']='verified';source['saved_result']={'scope':scope}
        scope['objects_setting']={'value':'A grassy field with a trophy.'}
        source['clips']=[{'run':'child','window':'chunk','receipt_sha256':'receipt','scope':copy.deepcopy(scope)}]
        source['clips'][0]['scope']['id']='chunk'
        return source

    def test_upgrade_equals_fresh_composition_and_preserves_all_other_fields(self):
        for source in (self.source(),item()):
            old=old_payload(source);before=copy.deepcopy(old)
            upgraded=u.upgrade_payload(old)
            fresh=copy.deepcopy(source);reader.consolidate([fresh])
            self.assertEqual(upgraded,p.output(fresh))
            self.assertEqual(old,before)
            for field in ('actions','faces','pose_tracking','audio','location','statue_interactions'):
                self.assertEqual(old['consolidated_summary'][field],upgraded['consolidated_summary'][field])

    def test_upgrade_keeps_source_fences_and_reuses_concurrent_identical_writes(self):
        source=self.source();payload=old_payload(source);db=Database()
        row=(source['asset'],p.input_digest(source),source['source_sha256'],source['binding_digest'],
             source['run'],source['summary_receipt_sha256'],payload,p.digest(payload))
        self.assertEqual(u.save(db,row),'published')
        self.assertEqual(u.save(db,row),'reused')
        with patch.object(reader,'consolidate',side_effect=AssertionError('read_composition_forbidden')):
            current=copy.deepcopy(source);p.apply_saved(db,[current])
            self.assertIn('Name00: Waving',current['summary'])
            changed=copy.deepcopy(source);changed['people']['named_people'][0]['name']='Changed'
            p.apply_saved(db,[changed]);self.assertEqual(changed['summary_publication']['status'],'pending')
        self.assertEqual(p.publish(db,source),'reused')

    def test_upgrade_promotes_named_chunk_actions_when_whole_video_has_no_actors(self):
        source=self.source()
        source['saved_result']['scope']['actors']=[]
        source['saved_result']['scope']['description']={'value':'Two people at an event.'}
        old=old_payload(source)
        self.assertIn('Two people',old['summary'])
        upgraded=u.upgrade_payload(old)
        self.assertNotIn('Two people',upgraded['summary'])
        self.assertIn('Name00: Waving to the camera.',upgraded['summary'])
        self.assertIn('Name01: Waving to the camera.',upgraded['summary'])
        fresh=copy.deepcopy(source);reader.consolidate([fresh])
        self.assertEqual(upgraded,p.output(fresh))

    def test_corruption_or_conflicting_payload_is_rejected(self):
        source=self.source();payload=old_payload(source);db=Database()
        row=(source['asset'],p.input_digest(source),source['source_sha256'],source['binding_digest'],
             source['run'],source['summary_receipt_sha256'],payload,p.digest(payload))
        with self.assertRaisesRegex(ValueError,'source_digest'):u.save(db,(*row[:-1],'wrong'))
        u.save(db,row)
        key=p.key(source);stored=db.rows[key];corrupt=copy.deepcopy(stored[0]);corrupt['summary']='different'
        db.rows[key]=(corrupt,p.digest(corrupt),stored[2])
        with self.assertRaisesRegex(ValueError,'publication_conflict'):u.save(db,row)


if __name__=='__main__':unittest.main()
