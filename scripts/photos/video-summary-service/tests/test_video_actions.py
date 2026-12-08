"""Saved video counts must never upgrade scene text or partial identity evidence."""
import json
import hashlib
import re
from pathlib import Path
import os
import unittest
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import patch
import psycopg
from psycopg.types.json import Jsonb
from video_summary_service import video_actions as v, query_registry as q, action_index
from test_photo_actions import uid

PLAN=dict(view='matches',coverage='any',gap='all',face_backfill='any')


class PlanTest(unittest.TestCase):
    def test_provider_upgrade_recompiles_cached_natural_language_binding(self):
        bindings={}
        class Database:
            def execute(self,sql,params=None):
                if 'INSERT INTO video_summary_queries.bindings' in sql:
                    bindings[params[0]]=(params[2],params[3],PLAN)
                row=bindings.get(params[0]) if 'SELECT query_id::text,revision,params' in sql else None
                return SimpleNamespace(fetchone=lambda:row)
        @contextmanager
        def connection(write=False):
            yield Database()
        def compiled(text):
            return dict(profile=v.PROFILE,status='supported',provider='video_actions'),PLAN
        def definition(query_id,revision):
            return dict(query_id=query_id,revision=revision,definition=compiled('')[0])
        with patch.object(q,'connection',connection),patch.object(q,'get_definition',definition),patch.object(q,'compile_query',side_effect=compiled) as model:
            first=q.register('saved named video actions')
            replay=q.register('saved named video actions')
            self.assertFalse(first['reused']);self.assertTrue(replay['reused'])
            self.assertEqual(model.call_count,1)
            with patch.object(v,'PROFILE',v.PROFILE+'-next'):
                upgraded=q.register('saved named video actions')
            self.assertFalse(upgraded['reused'])
            self.assertNotEqual(first['query_id'],upgraded['query_id'])
            self.assertEqual(model.call_count,2)

    def test_video_provider_compiles_and_replays_without_model_or_photo_provider(self):
        definition,params=q.validate_definition(dict(status='supported',provider='video_actions',filter_json=json.dumps(PLAN),semantic_query='',limitations=[],explanation='Saved video actions'))
        with patch.object(v,'run',return_value={'results':[]}) as run,patch.object(q,'compile_query') as model:
            result=q.execute(dict(query_id=uid(1),revision=1,definition=definition),params,3)
        run.assert_called_once_with(PLAN,3,None);model.assert_not_called()
        self.assertEqual(result['provider'],'video_actions')
        for bad in ({**PLAN,'name':'invented'},{**PLAN,'face_backfill':'done'},{**PLAN,'gap':'unnamed_face'}):
            with self.assertRaises(ValueError):v.options(bad)

    def test_count_requests_are_bounded_and_release_slot_after_failure(self):
        definition,params=q.validate_definition(dict(status='supported',provider='video_actions',filter_json=json.dumps(PLAN),semantic_query='',limitations=[],explanation='Saved actions'))
        saved=dict(query_id=uid(1),revision=1,definition=definition)
        with q.ACTION_QUERY_SLOT,patch.object(v,'run') as run:
            with self.assertRaises(psycopg.OperationalError):q.execute(saved,params,3)
            run.assert_not_called()
        with patch.object(v,'run',side_effect=psycopg.OperationalError('fixture')):
            with self.assertRaises(psycopg.OperationalError):q.execute(saved,params,3)
        with patch.object(v,'run',return_value={'results':[]}):
            self.assertEqual(q.execute(saved,params,3)['provider'],'video_actions')


@unittest.skipUnless(os.environ.get('PHOTO_ACTION_TEST_DSN'),'PostgreSQL fixture DSN required')
class SQLTest(unittest.TestCase):
    def setUp(self):
        self.db=psycopg.connect(os.environ['PHOTO_ACTION_TEST_DSN']);self.addCleanup(self.db.close)
        self.db.execute('''CREATE SCHEMA household_video_action_evaluation;
          CREATE SCHEMA household_video_index;CREATE SCHEMA video_summary_publications;
          CREATE TABLE household_video_action_evaluation.rough_campaign_sources(asset text,profile text,source_version text,source_sha256 text,binding_digest text);
          CREATE TABLE household_video_action_evaluation.video_versions(video_id text,version_id text,source_sha256 text,binding_digest text);
          CREATE TABLE household_video_action_evaluation.enrichment_result_keys(video_id text,version_id text,run text,model text,scope_kind text,window_id text);
          CREATE TABLE household_video_action_evaluation.enrichment_runs(video_id text,version_id text,run text,committed_at float);
          CREATE TABLE household_video_action_evaluation.model_results(run text,model text,window_id text,receipt_sha256 text);
          CREATE TABLE household_video_action_evaluation.rough_tasks(id text,asset text,status text,kind text,profile text);
          CREATE TABLE household_video_index.partition_data(asset text,source_version text,samples int);
          CREATE VIEW household_video_index.partitions AS SELECT * FROM household_video_index.partition_data;
          CREATE TABLE household_video_index.provenance_data(asset text,binding_digest text);
          CREATE TABLE household_video_index.frames(asset text,sample text,frame_digest text,pts bigint,time_base text,origin_pts bigint);
          CREATE TABLE video_summary_publications.revisions(asset text,composer_version text,input_sha256 text,published_at float,source_sha256 text,binding_digest text,run text,summary_receipt_sha256 text,payload jsonb,payload_sha256 text);
          CREATE TABLE public.household_video_native_face_frames(asset text,source_version text,sample_id text,frame_asset uuid,receipt_sha256 text,evidence jsonb,observed float);
          CREATE TABLE public.household_video_native_faces(asset text,source_version text,face_id uuid,frame_asset uuid,receipt_sha256 text,evidence jsonb,observed float);
          CREATE TABLE public.household_video_native_face_identity_current(asset text,source_version text,face_id uuid,frame_asset uuid,person_id uuid,observed float);
        ''')
        schema=(Path(__file__).resolve().parents[1]/'kubernetes/video-action-index.sql').read_text()
        self.db.execute(re.sub(r'(GRANT|ALTER TABLE|ALTER MATERIALIZED VIEW)[^;]+;', '', schema))
        self.names=[dict(person_id=uid(100),name='Actor'),dict(person_id=uid(101),name='Companion')]
        self.version=json.dumps(['/synthetic/video.mp4','2026-01-01T00:00:00Z',123,'checksum'])
        self.claims={}
        for n in range(1,6):
            asset=uid(n); run='general-'+str(n)
            self.db.execute("INSERT INTO household_video_action_evaluation.rough_campaign_sources VALUES(%s,'general-daft-library-v1',%s,'sha','binding')",(asset,self.version))
            self.db.execute("INSERT INTO household_video_action_evaluation.video_versions VALUES(%s,'v','sha','binding')",(asset,))
            self.db.execute("INSERT INTO household_video_action_evaluation.enrichment_result_keys VALUES(%s,'v',%s,'linked_generic_v1','video','video')",(asset,run))
            self.db.execute("INSERT INTO household_video_action_evaluation.enrichment_runs VALUES(%s,'v',%s,1)",(asset,run))
            self.db.execute("INSERT INTO household_video_action_evaluation.model_results VALUES(%s,'linked_generic_v1','video','receipt')",(run,))
            self.db.execute("INSERT INTO household_video_action_evaluation.rough_tasks VALUES(%s,%s,'complete','general_video','general-daft-library-v1')",(str(n),asset))
            self.db.execute("INSERT INTO household_video_index.partition_data VALUES(%s,'sha',%s)",(asset,1 if n<5 else 0))
            self.db.execute("INSERT INTO household_video_index.provenance_data VALUES(%s,'binding')",(asset,))
            if n<5:
                self.db.execute("INSERT INTO household_video_index.frames VALUES(%s,'sample','frame-sha',0,'1/30',0)",(asset,))
                receipt=dict(source_sha256='sha',binding_digest='binding',sample=dict(id='sample',sha256='frame-sha',source_sha256='sha',pts=0,time_base='1/30',origin_pts=0,geometry=dict(output=[100,100])),native=dict(state='detected',faces=[]),recognition=dict(complete=True))
                if n==4:receipt['native']=dict(state='pending',faces=None)
                self.db.execute('INSERT INTO household_video_native_face_frames VALUES(%s,%s,\'sample\',%s,\'receipt\',%s,1)',(asset,self.version,uid(n+200),Jsonb(receipt)))
            if n<4:
                face=dict(source_sha256='sha',frame_sha256='frame-sha',sample_id='sample',person_id=uid(100),geometry_status='in_bounds',native_image_extent=[100,100],box=[10,20,30,40])
                self.db.execute("INSERT INTO household_video_native_faces VALUES(%s,%s,%s,%s,'receipt',%s,1)",(asset,self.version,uid(n+10),uid(n+200),Jsonb(face)))
                self.db.execute("INSERT INTO household_video_native_face_identity_current VALUES(%s,%s,%s,%s,%s,1)",(asset,self.version,uid(n+10),uid(n+200),uid(100)))
            link=dict(face_id=uid(n+10),person_id=uid(100),sample_id='sample',frame_sha256='frame-sha',method='source_current_keyframe_unique_body_containment',track='T1',frame_index=0)
            self.claims[n]=[dict(name='Actor',person_id=uid(100),value='Actor: waving.',track='T1',evidence_frames=[0],identity_evidence=[link])] if n<3 else []

    def query(self,plan=None,after=None,limit=3,refresh=True):
        self.db.execute('DELETE FROM video_summary_publications.revisions')
        for n,claims in self.claims.items():
            if n==5:continue
            payload=dict(identity_resolved=dict(narrative=dict(value='A person standing.',actor_actions=claims)))
            digest=hashlib.sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest()
            self.db.execute("INSERT INTO video_summary_publications.revisions VALUES(%s,%s,%s,1,'sha','binding',%s,'receipt',%s,%s)",(uid(n),v.COMPOSER_VERSION,digest,'general-'+str(n),Jsonb(payload),digest))
        if refresh:action_index.refresh(self.db)
        return self.db.execute(v.SQL,dict(composer=v.COMPOSER_VERSION,names=json.dumps(self.names),after=after,limit=limit,**(plan or PLAN))).fetchone()[0]

    def test_distinct_counts_completion_and_no_scene_action_promotion(self):
        r=self.query();c=r['counts']
        self.assertEqual(c['indexed_videos'],5);self.assertEqual(c['videos_with_faces'],3)
        self.assertEqual(c['videos_with_named_faces_and_actions'],2)
        self.assertEqual([c['videos_face_backfill_'+k] for k in ['complete','incomplete','unknown']],[3,1,1])
        self.assertEqual(r['gap_counts']['missing_openlabel_mapping'],2)
        self.assertEqual(r['results'][0]['face_backfill']['status'],'complete')
        self.assertEqual(self.query({**PLAN,'face_backfill':'incomplete'})['counts']['matching_videos'],0)

    def test_saved_person_assignment_and_explicit_link_method_required(self):
        self.db.execute('UPDATE household_video_native_face_identity_current SET person_id=%s WHERE asset=%s',(uid(101),uid(1)))
        self.claims[2][0]['identity_evidence'].append(dict(self.claims[2][0]['identity_evidence'][0],method='unlinked'))
        r=self.query();self.assertEqual(r['counts']['matching_videos'],0)
        self.assertEqual(r['gap_counts']['saved_action_link_unresolved'],2)

    def test_companion_cannot_retain_a_stale_named_action(self):
        self.claims[1][0]['companion_identity']=dict(person_id=uid(101),identity_evidence=[dict(self.claims[1][0]['identity_evidence'][0],person_id=uid(101))])
        self.assertEqual(self.query()['counts']['matching_videos'],1)
        self.claims[2][0]['identity_evidence'][0].pop('method')
        self.assertEqual(self.query()['counts']['matching_videos'],0)

    def test_receipt_source_and_completed_task_are_required(self):
        self.db.execute("UPDATE household_video_native_face_frames SET observed=2,evidence=jsonb_set(evidence,'{binding_digest}','\"changed\"') WHERE asset=%s",(uid(1),))
        # Frame completion validation is separate from saved named-person/action presence.
        r=self.query();self.assertEqual(r['counts']['matching_videos'],2)
        self.assertEqual(r['counts']['videos_face_backfill_incomplete'],2)
        self.db.execute("UPDATE household_video_action_evaluation.rough_tasks SET status='pending' WHERE asset=%s",(uid(2),))
        self.assertEqual(self.query()['counts']['indexed_videos'],4)
        self.assertEqual(self.query()['counts']['matching_videos'],1)

    def test_saved_face_presence_still_requires_current_video_source(self):
        self.query()
        self.db.execute("UPDATE household_video_index.partition_data SET source_version='changed' WHERE asset=%s",(uid(1),))
        result=self.query()
        self.assertEqual(result['counts']['indexed_videos'],4)
        self.assertEqual(result['counts']['matching_videos'],1)

    def test_counts_and_disjoint_pages_and_reference_name_change(self):
        a=self.query(limit=1);b=self.query(after=a['results'][0]['asset'],limit=1)
        self.assertEqual(a['counts'],b['counts']);self.assertNotEqual(a['results'][0]['asset'],b['results'][0]['asset'])
        self.names[0]['name']='Renamed actor'
        c=self.query();self.assertNotEqual(a['generation'],c['generation'])
        self.assertEqual(c['results'][0]['actions'][0]['name'],'Renamed actor')
        self.assertEqual(c['results'][0]['actions'][0]['saved_name'],'Actor')
        self.names=[]
        unnamed=self.query()['counts']
        self.assertEqual(unnamed['matching_videos'],0)
        self.assertEqual(unnamed['videos_with_individually_linked_actions'],2)
        self.assertEqual(unnamed['videos_with_named_faces_and_actions'],0)

    def test_expired_or_partial_projection_is_service_gap_not_ingestion(self):
        self.query()
        self.db.execute("UPDATE video_action_queries.coverage_checkpoint SET checked_at=now()-interval '11 minutes'")
        result=self.query({**PLAN,'view':'gaps'},refresh=False)
        self.assertFalse(result['counts_complete'])
        self.assertEqual(result['gap_counts'],{'query_index_pending':5})
        self.assertEqual(result['results'][0]['face_backfill']['status'],'unknown')
        self.assertEqual(self.query(refresh=False)['counts']['matching_videos'],0)
        self.db.execute('UPDATE video_action_queries.coverage_checkpoint SET checked_at=now(),complete=false')
        self.assertFalse(self.query(refresh=False)['counts_complete'])

    def test_query_returns_video_links_without_reading_frame_tables(self):
        result=self.query()
        # Existing per-video aggregates suffice even when frame tables are unavailable.
        self.db.execute('ALTER TABLE household_video_native_face_frames RENAME TO hidden_frames')
        self.db.execute('ALTER TABLE video_action_queries.face_facts RENAME TO hidden_faces')
        again=self.query(refresh=False)
        self.assertEqual(again['counts'],result['counts'])
        self.assertTrue(all(r['immich_url'].endswith('/photos/'+r['asset']) for r in again['results']))
        self.assertNotIn('frame_asset',json.dumps(again))

    def test_completion_uses_saved_catalog_totals_without_frame_scan(self):
        self.query()
        self.db.execute('ALTER TABLE household_video_index.frames RENAME TO archived_frame_rows')
        self.db.execute('UPDATE household_video_index.partition_data SET samples=2 WHERE asset=%s',(uid(1),))
        result=self.query()
        self.assertEqual(result['counts']['videos_face_backfill_incomplete'],2)
        self.assertEqual(result['counts']['matching_videos'],2)

    def test_refresh_failure_keeps_previous_coverage_checkpoint(self):
        self.query()
        before=self.db.execute('SELECT checked_at FROM video_action_queries.coverage_checkpoint').fetchone()
        with patch.object(action_index,'refresh_coverage',side_effect=RuntimeError('fixture')):
            with self.assertRaises(RuntimeError):action_index.refresh(self.db)
        self.assertEqual(self.db.execute('SELECT checked_at FROM video_action_queries.coverage_checkpoint').fetchone(),before)

    def test_changed_rows_are_batched_and_partial_checkpoint_is_explicit(self):
        self.db.execute("""INSERT INTO household_video_native_face_frames
          SELECT asset,source_version,'bulk-'||n,frame_asset,receipt_sha256,evidence,observed
          FROM household_video_native_face_frames CROSS JOIN generate_series(1,4100) n
          WHERE asset=%s""",(uid(1),))
        first=action_index.refresh(self.db)
        self.assertEqual(first['frames'],4096)
        self.assertFalse(self.db.execute('SELECT complete FROM video_action_queries.coverage_checkpoint').fetchone()[0])
        second=action_index.refresh(self.db)
        self.assertEqual(second['frames'],8)
        self.assertTrue(self.db.execute('SELECT complete FROM video_action_queries.coverage_checkpoint').fetchone()[0])

    def test_query_index_lag_is_explicit_and_worker_is_idempotent(self):
        first=self.query()
        self.assertTrue(first['counts_complete'])
        self.assertEqual(action_index.refresh(self.db),dict(frames=0,faces=0,publications=0))
        self.db.execute("UPDATE household_video_native_face_frames SET observed=2,receipt_sha256='receipt-2' WHERE asset=%s",(uid(1),))
        lag=self.query(refresh=False)
        self.assertTrue(lag['counts_complete'])
        self.assertEqual(lag['counts']['matching_videos'],2)
        self.assertIsNotNone(lag['evidence_as_of'])
        # Discovery reads the disclosed saved checkpoint, not raw frame changes.
        ready=self.query()
        self.assertTrue(ready['counts_complete'])
        self.assertEqual(ready['counts']['matching_videos'],2)
        prior=self.db.execute('SELECT previous_receipt,previous_observed FROM video_action_queries.frame_facts WHERE asset=%s',(uid(1),)).fetchone()
        self.assertEqual(prior[1],1)

    def test_migration_keeps_api_read_only_and_writer_off_native_mutations(self):
        self.query()
        self.db.execute('CREATE ROLE video_summary_reader; CREATE ROLE video_summary_composer')
        self.db.execute((Path(__file__).resolve().parents[1]/'kubernetes/video-action-index.sql').read_text())
        self.assertTrue(self.db.execute("SELECT ispopulated FROM pg_matviews WHERE schemaname='video_action_queries' AND matviewname='face_coverage'").fetchone()[0])
        flags=self.db.execute("""SELECT
          has_table_privilege('video_summary_reader','video_action_queries.frame_facts','SELECT'),
          has_table_privilege('video_summary_reader','video_action_queries.frame_facts','INSERT'),
          has_table_privilege('video_summary_composer','video_action_queries.frame_facts','UPDATE'),
          has_table_privilege('video_summary_composer','household_video_native_faces','UPDATE')""").fetchone()
        self.assertEqual(flags,(True,False,True,False))
        # The existing publication migration supplies these read permissions.
        self.db.execute('GRANT USAGE ON SCHEMA video_summary_publications TO video_summary_composer; GRANT SELECT ON video_summary_publications.revisions TO video_summary_composer')
        self.db.execute('SET LOCAL ROLE video_summary_composer')
        self.assertEqual(action_index.refresh(self.db),dict(frames=0,faces=0,publications=0))


if __name__=='__main__':unittest.main()
