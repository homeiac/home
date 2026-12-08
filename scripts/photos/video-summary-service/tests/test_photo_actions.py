"""Counterexamples for exact face–action joins, counts, paging and gaps."""
import copy
import json
import os
from pathlib import Path
import re
import unittest
from unittest.mock import patch

import psycopg
from video_summary_service import photo_actions as p, query_registry as q


def uid(number):
    return f'00000000-0000-4000-8000-{number:012d}'


PLAN = dict(view='matches', coverage='any', gap='all')


class PlanTest(unittest.TestCase):
    def test_compilation_is_parameterized_and_replay_uses_saved_provider(self):
        definition, params = q.validate_definition(dict(status='supported',provider='photo_actions',
            filter_json=json.dumps(PLAN),semantic_query='',limitations=[],explanation='Saved face actions'))
        with patch.object(p,'run',return_value={'results':[]}) as run, patch.object(q,'compile_query') as model:
            result=q.execute(dict(query_id=uid(1),revision=1,definition=definition),params,3)
        run.assert_called_once_with(PLAN,3,None)
        model.assert_not_called()
        self.assertEqual(result['provider'],'photo_actions')

    def test_unknown_predicates_and_mismatched_cursor_rejected(self):
        for plan in ({**PLAN,'person':'invented'}, {**PLAN,'view':'enqueue'}, {**PLAN,'coverage':'some'},
                     {**PLAN,'gap':'source_changed'}):
            with self.assertRaises(ValueError):p.options(plan)
        cursor=p.cursor_for('a'*64,PLAN,uid(1))
        self.assertEqual(p.read_cursor(cursor,'a'*64,PLAN),uid(1))
        for generation, plan in [('b'*64,PLAN),('a'*64,{**PLAN,'view':'gaps'})]:
            with self.assertRaises(ValueError):p.read_cursor(cursor,generation,plan)


@unittest.skipUnless(os.environ.get('PHOTO_ACTION_TEST_DSN'),'PostgreSQL fixture DSN required')
class SQLTest(unittest.TestCase):
    def setUp(self):
        self.db=psycopg.connect(os.environ['PHOTO_ACTION_TEST_DSN'])
        self.addCleanup(self.db.close)
        self.db.execute('''CREATE TEMP TABLE asset(id uuid,"ownerId" uuid,"libraryId" uuid,type text,visibility text,
            "deletedAt" timestamptz,"isOffline" bool,checksum bytea,"originalFileName" text,
            "fileCreatedAt" timestamptz,"fileModifiedAt" timestamptz);
          CREATE TEMP TABLE asset_exif("assetId" uuid,"fileSizeInByte" bigint);
          CREATE TEMP TABLE asset_face(id uuid,"assetId" uuid,"ownerId" uuid,"personGroupId" uuid,
            "deletedAt" timestamptz,"isVisible" bool,"boundingBoxX1" int,"boundingBoxY1" int,
            "boundingBoxX2" int,"boundingBoxY2" int,"imageWidth" int,"imageHeight" int);
          CREATE TEMP TABLE person("personGroupId" uuid,"ownerId" uuid,name text,"isHidden" bool)''')
        schema=(Path(__file__).resolve().parents[1]/'kubernetes/photo-actions.sql').read_text()
        schema=re.sub(r'GRANT[^;]+;', '', schema)
        self.db.execute(schema)
        self.owner,self.library=uid(900),uid(901)
        self.saved=[]
        for n in range(1,6):
            self.db.execute('INSERT INTO asset VALUES(%s,%s,%s,\'IMAGE\',\'timeline\',NULL,false,decode(\'ab\',\'hex\'),%s,now(),now())',
                (uid(n),self.owner,self.library,f'synthetic-{n}.jpg'))
            self.saved.append(dict(asset=uid(n),checksum='ab',modified=None,size=None,state='unresolved',
                reason='saved_predicates_not_exhaustive',media='Photo',faces=[]))
        for n,asset in [(11,1),(12,1),(21,2),(31,3),(41,4)]:
            self.db.execute('INSERT INTO person VALUES(%s,%s,%s,false)',(uid(n+100),self.owner,f'Actor {n}'))
            self.db.execute('INSERT INTO asset_face VALUES(%s,%s,%s,%s,NULL,true,10,20,30,40,100,100)',
                (uid(n),uid(asset),self.owner,uid(n+100)))
            self.saved[asset-1]['faces'].append(dict(id=uid(n),box=[.1,.2,.3,.4],actions=[]))
        self.action=dict(id='occurrence-1',code='ACT.002',verb='holds',target=uid(12),role='held_person',unresolved=False)
        self.saved[0]['faces'][0]['actions']=[self.action]
        self.saved[1]['faces'][0]['actions']=[dict(self.action,id='occurrence-2',target=None,role='')]
        self.saved[2]['faces'][0]['actions']=[dict(self.action,id='occurrence-3',target=None,role='',unresolved=True)]

    def run_sql(self,plan=None,after=None,limit=3):
        import hashlib
        payload=json.dumps(self.saved)
        generation=hashlib.sha256(payload.encode()).hexdigest()
        self.db.execute('INSERT INTO photo_action_queries.snapshots(digest,manifest,payload) VALUES(%s,\'{}\',%s) ON CONFLICT DO NOTHING',(generation,payload))
        self.db.execute('DELETE FROM photo_action_queries.actions')
        self.db.execute('DELETE FROM photo_action_queries.faces')
        self.db.execute('DELETE FROM photo_action_queries.photos')
        for row in self.saved:
            self.db.execute('INSERT INTO photo_action_queries.photos VALUES(%s,%s,%s,%s,%s,%s,%s,%s)',
                (generation,*[row[k] for k in ('asset','checksum','modified','size','state','reason','media')]))
            for face in row['faces']:
                self.db.execute('INSERT INTO photo_action_queries.faces VALUES(%s,%s,%s,%s)',(generation,row['asset'],face['id'],face['box']))
                for action in face['actions']:
                    self.db.execute('INSERT INTO photo_action_queries.actions VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s)',
                        (generation,row['asset'],face['id'],*[action[k] for k in ('id','code','verb','target','role','unresolved')]))
        return self.db.execute(p.SQL,dict(generation=generation,owner=self.owner,library=self.library,
            after=after,limit=limit,**(plan or PLAN))).fetchone()[0]

    def test_counts_are_distinct_photos_and_actions_not_assigned_to_every_face(self):
        result=self.run_sql()
        self.assertEqual(result['counts'],dict(saved_scope_photos=5,current_visible_photos=5,
            photos_with_faces=4,photos_with_named_faces=4,photos_with_individually_linked_actions=2,
            photos_with_named_faces_and_actions=2,photos_all_faces_named_and_linked=1,photos_with_gaps=4,matching_photos=2))
        first=result['results'][0]
        self.assertEqual(first['linked_face_count'],1)
        self.assertEqual(first['faces'][0]['actions'][0]['target_name'],'Actor 12')
        self.assertEqual(first['faces'][1]['actions'],[])
        self.assertFalse(first['face_action_coverage_complete'])
        self.assertEqual(self.run_sql({**PLAN,'coverage':'all'})['counts']['matching_photos'],1)

    def test_gaps_and_keyset_paging_share_counts(self):
        gaps=self.run_sql({**PLAN,'view':'gaps'},limit=1)
        self.assertEqual(gaps['counts']['matching_photos'],4)
        self.assertEqual(gaps['gap_counts']['no_native_faces'],1)
        self.assertEqual(gaps['gap_counts']['missing_individual_action'],3)
        self.assertEqual(gaps['gap_counts']['unresolved_participants'],1)
        page2=self.run_sql({**PLAN,'view':'gaps'},after=gaps['results'][0]['asset'],limit=1)
        self.assertNotEqual(gaps['results'][0]['asset'],page2['results'][0]['asset'])
        self.assertEqual(gaps['counts'],page2['counts'])

    def test_source_face_target_and_scope_counterexamples(self):
        self.saved[0]['checksum']='cd'
        self.saved[1]['faces'][0]['box'][0]=.15
        result=self.run_sql({**PLAN,'view':'gaps'})
        self.assertEqual(result['counts']['photos_with_individually_linked_actions'],0)
        self.assertEqual(result['gap_counts']['source_changed'],1)
        self.assertEqual(result['gap_counts']['face_geometry_changed'],1)
        self.saved[0]['checksum']='ab'
        # Target on a different photo cannot satisfy a same-photo actor relation.
        self.saved[0]['faces'][0]['actions'][0]['target']=uid(21)
        self.assertEqual(self.run_sql()['counts']['photos_with_individually_linked_actions'],0)
        self.db.execute('UPDATE asset SET "ownerId"=%s WHERE id=%s',(uid(999),uid(1)))
        self.assertEqual(self.run_sql()['counts']['current_visible_photos'],4)

    def test_current_names_visibility_and_unnamed_actions(self):
        self.db.execute('UPDATE person SET name=\'Renamed actor\' WHERE "personGroupId"=%s',(uid(111),))
        self.assertEqual(self.run_sql()['results'][0]['faces'][0]['name'],'Renamed actor')
        self.db.execute('UPDATE person SET name=\'\' WHERE "personGroupId"=%s',(uid(121),))
        result=self.run_sql()
        self.assertEqual(result['counts']['photos_with_individually_linked_actions'],2)
        self.assertEqual(result['counts']['photos_with_named_faces_and_actions'],1)
        self.db.execute('UPDATE asset SET "deletedAt"=now() WHERE id=%s',(uid(1),))
        self.assertEqual(self.run_sql()['counts']['matching_photos'],0)

    def test_stale_and_collage_evidence_is_withheld(self):
        self.saved[0]['state']='stale'
        self.saved[1]['media']='Collage'
        result=self.run_sql({**PLAN,'view':'gaps'})
        self.assertEqual(result['counts']['photos_with_individually_linked_actions'],0)
        self.assertEqual(result['gap_counts']['saved_evidence_withheld'],2)

    def test_all_targets_required_and_duplicate_roles_do_not_inflate_counts(self):
        duplicate=copy.deepcopy(self.action)
        self.saved[0]['faces'][0]['actions'].append(duplicate)
        self.assertEqual(self.run_sql()['counts']['matching_photos'],2)
        duplicate['target']=uid(21)  # Different photo, despite a valid native face.
        result=self.run_sql()
        self.assertEqual(result['counts']['matching_photos'],1)
        self.assertEqual(result['gap_counts']['unresolved_participants'],2)

    def test_modified_version_and_invalid_native_boxes_withheld(self):
        self.saved[0]['modified']='2000-01-01T00:00:00Z'
        self.db.execute('UPDATE asset_face SET "boundingBoxX1"=-1 WHERE id=%s',(uid(21),))
        result=self.run_sql({**PLAN,'view':'gaps'})
        self.assertEqual(result['counts']['matching_photos'],5)
        self.assertEqual(result['counts']['photos_with_individually_linked_actions'],0)


if __name__=='__main__':
    unittest.main()
