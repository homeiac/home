"""Real PostgreSQL transaction/replay/visibility tests, no production mutations."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).parent))
from pg_index import Postgres,COLUMNS,field,literal

PG=Path(os.environ.get('POSTGRES_BIN','/opt/homebrew/opt/postgresql@16/bin'))


def fixture(root,asset):
    root.mkdir();frame=root/'frame.jpg';frame.write_bytes(b'frame')
    sample={'id':'sample','pts':7,'time_base':'1/30','origin_pts':0,'file':frame.name,'sha256':hashlib.sha256(frame.read_bytes()).hexdigest()}
    payload={'samples':[sample]};manifest=root/'manifest.json';manifest.write_text(json.dumps({'payload':payload,'sha256':hashlib.sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest()}))
    db=root/'delta.sqlite3'
    values={'partitions':(asset,'source','evidence',str(manifest),json.loads(manifest.read_bytes())['sha256'],1,1,1,'current access required'),
            'provenance':(asset,'binding','{"policy":"literal\\n"}'),
            'observations':(asset,'occurrence','sample','track',7/30,7,'1/30',0,'unique',1,2.0,str(frame),sample['sha256'],'null')}
    with sqlite3.connect(db) as c:
        for name,cols in COLUMNS.items():
            if name=='frames':continue
            numbers={'samples','occurrences','supported','pts','origin_pts','pose'}
            reals={'time','wrist_speed'}
            c.execute('CREATE TABLE '+name+'('+','.join('"'+col+'" '+('REAL' if col in reals else 'INTEGER' if col in numbers else 'TEXT') for col in cols)+')')
            c.execute('INSERT INTO '+name+' VALUES('+','.join('?' for _ in cols)+')',values[name])
    return db,manifest,values


class PostgresTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder=tempfile.TemporaryDirectory(prefix='video-pg-test-',dir='/private/tmp')
        cls.root=Path(cls.folder.name);cls.data=cls.root/'data'
        subprocess.run([str(PG/'initdb'),'-D',str(cls.data),'-U','postgres','-A','trust','--no-locale','--encoding=UTF8'],check=True,stdout=subprocess.DEVNULL)
        subprocess.run([str(PG/'pg_ctl'),'-D',str(cls.data),'-l',str(cls.root/'log'),'-o',"-c listen_addresses='' -c unix_socket_directories='"+str(cls.root)+"'",'-w','start'],check=True,stdout=subprocess.DEVNULL)
        cls.pg=Postgres([str(PG/'psql'),'-h',str(cls.root),'-XqAt','-U','postgres','-d','postgres','-v','ON_ERROR_STOP=1'])
    @classmethod
    def tearDownClass(cls):
        subprocess.run([str(PG/'pg_ctl'),'-D',str(cls.data),'-m','fast','-w','stop'],check=True,stdout=subprocess.DEVNULL)
        cls.folder.cleanup()
    def setUp(self):
        self.pg.sql('DROP SCHEMA IF EXISTS household_video_index CASCADE;')
        self.tmp=tempfile.TemporaryDirectory(dir=self.root)
        self.addCleanup(self.tmp.cleanup);self.work=Path(self.tmp.name)
        self.base,_,_=fixture(self.work/'a','a')
        self.delta,self.manifest,self.values=fixture(self.work/'b','b')
        self.pg.bootstrap(self.base,'revision','sha',Path(__file__).with_name('postgres_schema.sql'))
        self.output=json.loads(self.manifest.read_bytes())['sha256']
        self.row=('event','b','version','profile','attempt',self.output,str(self.manifest),'descriptor',1234.0)
    def test_baseline_and_frame_readback(self):
        self.assertTrue(self.pg.ready()['ready']);v=self.pg.query_asset('a')
        self.assertEqual(v['observations'],1);self.assertEqual(v['frames'][0]['frame_path'],str(self.work/'a/frame.jpg'))
        self.assertEqual(self.pg.assets(),{'a'})
    def test_baseline_uses_verified_index_not_historical_manifest_reads(self):
        self.pg.sql('DROP SCHEMA household_video_index CASCADE;')
        (self.work/'a/manifest.json').unlink()
        self.pg.bootstrap(self.base,'retained','sha',Path(__file__).with_name('postgres_schema.sql'))
        self.assertTrue(self.pg.query_asset('a')['frame_inventory']['complete'])
    def test_baseline_reports_unobserved_samples_as_incomplete_inventory(self):
        self.pg.sql('DROP SCHEMA household_video_index CASCADE;')
        with sqlite3.connect(self.base) as db:db.execute('UPDATE partitions SET samples=2')
        self.pg.bootstrap(self.base,'retained','sha',Path(__file__).with_name('postgres_schema.sql'))
        info=self.pg.query_asset('a')['frame_inventory']
        self.assertEqual((info['expected'],info['stored'],info['complete']),(2,1,False))
    def test_atomic_prepare_confirmation_and_replay(self):
        first=self.pg.import_delta(self.row,self.delta,self.manifest)
        self.assertFalse(first['confirmed']);self.assertIsNone(self.pg.query_asset('b')['partition'])
        self.pg.import_delta(self.row,self.delta,self.manifest)
        self.assertEqual(self.pg.confirm('event','descriptor')['confirmed'],True)
        self.pg.import_delta(self.row,self.delta,self.manifest)
        self.assertEqual(self.pg.query_asset('b')['observations'],1)
    def test_conflicting_event_rolls_back(self):
        self.pg.import_delta(self.row,self.delta,self.manifest)
        changed=list(self.row);changed[5]='other'
        with self.assertRaisesRegex(RuntimeError,'event_replay_conflict'):
            self.pg.import_delta(changed,self.delta,self.manifest)
        self.assertEqual(self.pg.event('event')['output_sha256'],self.output)
    def test_partition_conflict_rolls_back_event(self):
        self.pg.import_delta(self.row,self.delta,self.manifest);self.pg.confirm('event','descriptor')
        with sqlite3.connect(self.delta) as db:db.execute("UPDATE observations SET track='changed'")
        row=list(self.row);row[0]='second'
        with self.assertRaisesRegex(RuntimeError,'partition_replay_conflict'):
            self.pg.import_delta(row,self.delta,self.manifest)
        self.assertIsNone(self.pg.event('second'))
    def test_tampered_manifest_never_publishes(self):
        v=json.loads(self.manifest.read_bytes());v['payload']['samples'][0]['pts']=8;self.manifest.write_text(json.dumps(v))
        with self.assertRaisesRegex(ValueError,'frame_manifest_digest'):
            self.pg.import_delta(self.row,self.delta,self.manifest)
        self.assertIsNone(self.pg.event('event'))
    def test_retained_sibling_frames_preserve_native_paths(self):
        v=json.loads(self.manifest.read_bytes());v['payload']['samples'][0]['file']='../retained.jpg'
        retained=self.manifest.parent.parent/'retained.jpg';retained.write_bytes(b'frame')
        v['sha256']=hashlib.sha256(json.dumps(v['payload'],sort_keys=True).encode()).hexdigest()
        self.manifest.write_text(json.dumps(v))
        with sqlite3.connect(self.delta) as db:
            db.execute('UPDATE partitions SET payload_digest=?',(v['sha256'],))
            db.execute('UPDATE observations SET frame_path=?',(str(retained),))
        row=list(self.row);row[5]=v['sha256']
        self.pg.import_delta(row,self.delta,self.manifest);self.pg.confirm('event','descriptor')
        self.assertEqual(self.pg.query_asset('b')['frames'][0]['frame_path'],str(retained))
    def test_coherent_manifest_rewrite_still_requires_accepted_digest(self):
        v=json.loads(self.manifest.read_bytes());v['payload']['samples'][0]['pts']=99
        v['sha256']=hashlib.sha256(json.dumps(v['payload'],sort_keys=True).encode()).hexdigest()
        self.manifest.write_text(json.dumps(v))
        with self.assertRaisesRegex(ValueError,'frame_manifest_digest'):
            self.pg.import_delta(self.row,self.delta,self.manifest)
        self.assertIsNone(self.pg.event('event'))
    def test_foreign_asset_never_publishes(self):
        with sqlite3.connect(self.delta) as db:db.execute("UPDATE observations SET asset='foreign'")
        with self.assertRaisesRegex(ValueError,'delta_asset_scope'):
            self.pg.import_delta(self.row,self.delta,self.manifest)
        self.assertIsNone(self.pg.event('event'))
    def test_confirmation_pin_fence(self):
        self.pg.import_delta(self.row,self.delta,self.manifest)
        self.assertIsNone(self.pg.confirm('event','wrong'))
        self.assertIsNone(self.pg.query_asset('b')['partition'])
    def test_duplicate_bootstrap_does_not_change_live_data(self):
        with self.assertRaisesRegex(RuntimeError,'baseline_already_present'):
            self.pg.bootstrap(self.base,'different','sha',Path(__file__).with_name('postgres_schema.sql'))
        self.assertEqual(self.pg.ready()['baseline_revision'],'revision')
    def test_schema_rejects_missing_column(self):
        with sqlite3.connect(self.delta) as db:db.execute('ALTER TABLE observations ADD COLUMN unexpected TEXT')
        with self.assertRaisesRegex(ValueError,'delta_schema'):
            self.pg.import_delta(self.row,self.delta,self.manifest)
    def test_copy_escapes_meta_commands_and_nulls(self):
        strange="quote'\\.\nSELECT 1;\tend\\N"
        with sqlite3.connect(self.delta) as db:db.execute('UPDATE provenance SET policy=?',(strange,))
        self.pg.import_delta(self.row,self.delta,self.manifest);self.pg.confirm('event','descriptor')
        actual=self.pg.sql("SELECT json_build_object('p',policy) FROM household_video_index.provenance_data WHERE asset='b';")
        self.assertEqual(actual['p'],strange)
        self.assertEqual(field(None),r'\N');self.assertEqual(literal("'"),"''''")
        with self.assertRaises(ValueError):literal('\0')


if __name__=='__main__':unittest.main()
