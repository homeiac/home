"""Publication keys, atomic child membership and zero composition on API reads."""
import copy
from contextlib import contextmanager
import json
import unittest
from unittest.mock import patch

from video_summary_service import api,publications as p,reader
from test_identity_narrative import fixture, group_fixture


def item():
    value,scope=fixture()
    value.update(asset='asset',run='general-fixture',binding_digest='binding',summary_receipt_sha256='receipt',
        summary=None,saved_result={'scope':scope},clips=[],native_face_links=[],activity_candidates=[],
        native_action_results=[],current_specialist_enrichment=[],recorded_location=None,location_status='no_recorded_location',
        native_observations=[],immich_saved_context={'status':'available'},gps_enrichment={'status':'no_recorded_gps'})
    value['saved_preparation']['status']='verified'
    return value


class Cursor:
    def __init__(self,row):self.row=row
    def fetchone(self):return self.row


class Database:
    def __init__(self):self.rows={};self.inserts=0
    def execute(self,sql,params):
        if sql.lstrip().startswith('SELECT'):return Cursor(self.rows.get(tuple(params)))
        if sql.lstrip().startswith('INSERT'):
            self.inserts+=1;key=tuple(params[:3])
            if key in self.rows:return Cursor(None)
            self.rows[key]=(json.loads(params[7]),params[8],'saved-time')
            return Cursor((params[2],))
        raise AssertionError('unexpected mutation')


class PublicationTests(unittest.TestCase):
    def test_partial_group_saved_narrative_names_actions_not_just_parallel_fields(self):
        source=item();group,scope=group_fixture()
        group['people']['named_people'].pop()
        source.update(group);source['saved_preparation']['status']='verified'
        source['saved_result']={'scope':scope}
        source['clips']=[{'run':'child','window':'chunk','receipt_sha256':'child-receipt','scope':copy.deepcopy(scope)}]
        source['clips'][0]['scope']['id']='chunk'
        db=Database();p.publish(db,source)
        with patch.object(reader,'consolidate',side_effect=AssertionError('read_composition_forbidden')):
            p.apply_saved(db,[source])
        for text in (source['summary'],source['clips'][0]['identity_resolved']['narrative']['value']):
            self.assertIn('Name00: Waving to the camera.',text)
            self.assertIn('Name01: Waving to the camera.',text)
            self.assertNotIn('Three people',text)
        self.assertEqual(source['saved_result']['scope']['description']['value'],scope['description']['value'])

    def test_named_group_and_actions_are_saved_once_for_whole_video_and_chunks(self):
        source=item();group,scope=group_fixture()
        source.update(group);source['saved_preparation']['status']='verified'
        source['saved_result']={'scope':scope}
        source['clips']=[{'run':'child','window':'chunk','receipt_sha256':'child-receipt','scope':copy.deepcopy(scope)}]
        source['clips'][0]['scope']['id']='chunk'
        db=Database();self.assertEqual(p.publish(db,source),'published')
        with patch.object(reader,'consolidate',side_effect=AssertionError('read_composition_forbidden')):
            p.apply_saved(db,[source])
        self.assertTrue(source['summary'].startswith('Name00, Name01, and Name02 stand'))
        self.assertEqual(source['consolidated_summary']['actions']['status'],'available')
        self.assertEqual(source['consolidated_summary']['actions']['scene']['value'],'Name00, Name01, and Name02 wave to the camera.')
        self.assertEqual(source['consolidated_summary']['actions']['actors'][0]['activity']['value'],'Name00: Waving to the camera.')
        self.assertTrue(source['clips'][0]['identity_resolved']['description']['value'].startswith('Name00, Name01, and Name02'))
        self.assertEqual(db.inserts,1)

    def test_one_fingerprint_per_capture_for_publication_reuse_and_read(self):
        db=Database();source=item()
        with patch.object(p,'input_digest',wraps=p.input_digest) as fingerprint:
            self.assertEqual(p.publish(db,source),'published')
            self.assertEqual(fingerprint.call_count,1)
            fingerprint.reset_mock()
            self.assertEqual(p.publish(db,source),'reused')
            self.assertEqual(fingerprint.call_count,1)
            fingerprint.reset_mock()
            result=copy.deepcopy(source);p.apply_saved(db,[result])
            self.assertEqual(result['summary_publication']['status'],'current')
            self.assertEqual(fingerprint.call_count,1)

    def test_concurrent_insert_reuses_identical_and_rejects_conflicting_payload(self):
        class RacingDatabase(Database):
            def execute(self,sql,params):
                if sql.lstrip().startswith('INSERT'):
                    payload=json.loads(params[7])
                    if self.conflict:payload['summary']='Other concurrent output'
                    self.rows[tuple(params[:3])]=(payload,p.digest(payload),'saved-time')
                    return Cursor(None)
                return super().execute(sql,params)
        for conflict in (False,True):
            db=RacingDatabase();db.conflict=conflict
            if conflict:
                with self.assertRaisesRegex(ValueError,'conflicting_saved_summary_publication'):p.publish(db,item())
            else:self.assertEqual(p.publish(db,item()),'reused')

    def test_publish_once_then_repeated_reads_never_compose_or_write(self):
        db=Database();source=item();before=copy.deepcopy(source)
        self.assertEqual(p.publish(db,source),'published')
        self.assertEqual(source,before)
        with patch.object(reader,'consolidate',side_effect=AssertionError('read_composition_forbidden')):
            self.assertEqual(p.publish(db,source),'reused')
            for _ in range(2):
                result=copy.deepcopy(source);p.apply_saved(db,[result])
                self.assertTrue(result['summary'].startswith('Example stands'))
                self.assertEqual(result['summary_publication']['status'],'current')
        self.assertEqual(db.inserts,1)

    def test_any_changed_evidence_or_composer_withholds_old_revision(self):
        changes=[lambda v:v.update(source_sha256='new'),lambda v:v.update(run='new'),
            lambda v:v['people']['named_people'][0].update(name='New name'),
            lambda v:v['people']['named_people'][0].update(person_id='new-id'),
            lambda v:v['people']['named_people'][0]['evidence'][0].update(box=[0,0,1,1]),
            lambda v:v.update(transcript_segments=[{'text':'new'}]),
            lambda v:v['saved_result'].update(shared={'context':{'saved_audio':[{'audio_state':'uncertain_speech'}]}}),
            lambda v:v['saved_result']['scope']['hand_interactions'][0].update(summary='New action'),
            lambda v:v['native_frames'][0].update(frame_digest='new'),
            lambda v:v.update(gps_enrichment={'status':'cache_hit','new':'context'})]
        db=Database();source=item();p.publish(db,source)
        for mutate in changes:
            with self.subTest(change=mutate):
                changed=copy.deepcopy(source);mutate(changed);p.apply_saved(db,[changed])
                self.assertIsNone(changed['summary']);self.assertEqual(changed['summary_publication']['status'],'pending')
        with patch.object(p,'COMPOSER_VERSION','new-version'):
            changed=copy.deepcopy(source);p.apply_saved(db,[changed]);self.assertIsNone(changed['summary'])

    def test_unordered_sql_sets_have_stable_digest_but_coordinates_do_not(self):
        one=item();one['native_action_results']=[{'a':1},{'a':2}]
        two=copy.deepcopy(one);two['native_action_results'].reverse()
        self.assertEqual(p.input_digest(one),p.input_digest(two))
        two['people']['named_people'][0]['evidence'][0]['box'].reverse()
        self.assertNotEqual(p.input_digest(one),p.input_digest(two))

    def test_transient_missing_authority_is_not_published(self):
        for key,status in [('saved_preparation','saved_packet_unavailable'),('immich_saved_context','read_unavailable'),('gps_enrichment','cache_unavailable')]:
            value=item();value[key]['status']=status;db=Database()
            self.assertEqual(p.publish(db,value),'input_unavailable');self.assertEqual(db.inserts,0)
            p.apply_saved(db,[value]);self.assertIsNone(value['summary'])

    def test_payload_corruption_is_rejected(self):
        db=Database();value=item();p.publish(db,value);key=p.key(value)
        payload,sha,when=db.rows[key];payload['summary']='corrupted'
        with self.assertRaisesRegex(ValueError,'digest_mismatch'):p.apply_saved(db,[value])

    def test_identity_poll_time_does_not_invalidate_but_identity_change_does(self):
        one=item();one['native_face_links']=[{'current_identity':{'observed':1,'person_id':'same','identity_digest':'same'}}]
        two=copy.deepcopy(one);two['native_face_links'][0]['current_identity']['observed']=2
        self.assertEqual(p.input_digest(one),p.input_digest(two))
        two['native_face_links'][0]['current_identity']['person_id']='different'
        self.assertNotEqual(p.input_digest(one),p.input_digest(two))

    def test_old_and_new_identity_revisions_are_immutable_and_distinct(self):
        db=Database();old=item();p.publish(db,old)
        new=copy.deepcopy(old);new['people']['named_people'][0]['name']='Renamed'
        p.publish(db,new);self.assertEqual(len(db.rows),2)
        p.apply_saved(db,[old,new])
        self.assertTrue(old['summary'].startswith('Example'))
        self.assertTrue(new['summary'].startswith('Renamed'))

    def test_children_are_one_atomic_revision_and_changed_membership_withholds(self):
        db=Database();value=item();scope=copy.deepcopy(value['saved_result']['scope']);scope['id']='chunk'
        value['clips']=[{'run':'child','window':'chunk','receipt_sha256':'child-receipt','scope':scope}]
        p.publish(db,value);p.apply_saved(db,[value]);self.assertEqual(db.inserts,1)
        self.assertTrue(value['clips'][0]['identity_resolved']['description']['value'].startswith('Example'))
        value['clips'][0]['run']='new-child';p.apply_saved(db,[value])
        self.assertEqual(value['summary_publication']['status'],'pending')
        self.assertIsNone(value['summary'])
        self.assertNotIn('identity_resolved',value['clips'][0])

    def test_api_uses_only_saved_publication(self):
        db=Database();value=item();p.publish(db,value)
        @contextmanager
        def transaction(_):yield db
        with patch.object(api,'query_inputs',return_value=[value]),patch.object(api,'read_database',transaction), \
             patch.object(reader,'consolidate',side_effect=AssertionError('composition_forbidden')):
            result=api.query_video('asset')
        self.assertEqual(result[0]['summary_publication']['status'],'current');self.assertEqual(db.inserts,1)


if __name__=='__main__':unittest.main()
