"""Exercise Daft's real PG connector, atomic replay, and read-only native input."""
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import psycopg
from pg_results import connection, native_frames, prepare, publish
from progress_metrics import snapshot

PG=Path(os.environ.get('POSTGRES_BIN','/opt/homebrew/opt/postgresql@16/bin'))


class PostgresFrames(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder=tempfile.TemporaryDirectory(prefix='daft-pg-test-',dir='/private/tmp')
        cls.root=Path(cls.folder.name);cls.data=cls.root/'data'
        with socket.socket() as listener:
            listener.bind(('127.0.0.1',0));cls.port=listener.getsockname()[1]
        subprocess.run([str(PG/'initdb'),'-D',str(cls.data),'-U','postgres','-A','trust','--no-locale','--encoding=UTF8'],check=True,stdout=subprocess.DEVNULL)
        subprocess.run([str(PG/'pg_ctl'),'-D',str(cls.data),'-l',str(cls.root/'log'),'-o',
            "-h 127.0.0.1 -p "+str(cls.port)+" -c unix_socket_directories='"+str(cls.root)+"'",'-w','start'],check=True,stdout=subprocess.DEVNULL)
        cls.env=patch.dict(os.environ,PGHOST='127.0.0.1',PGPORT=str(cls.port),PGUSER='postgres',PGPASSWORD='',PGDATABASE='postgres')
        cls.env.start()

    @classmethod
    def tearDownClass(cls):
        cls.env.stop()
        subprocess.run([str(PG/'pg_ctl'),'-D',str(cls.data),'-m','fast','-w','stop'],check=True,stdout=subprocess.DEVNULL)
        cls.folder.cleanup()

    def test_real_connector_replay_and_read_only_native_views(self):
        with psycopg.connect(connection()) as db:db.execute('CREATE SCHEMA household_video_daft')
        prepare()
        receipt={'asset':'test-asset','source_version':'version-1','profile':'profile-1','backend':'cuda-nvdec',
            'executor':'test-fixture','geometry':{},'source_sha256':'source','code_sha256':{},'hardware_decode':True,
            'frames':[{'pts':20,'time_base':'1/600','file':'20.jpg','sha256':'frame-digest','is_key_frame':True,'interval_sample':True}]}
        retained={'sha256':'test-receipt','committed':'/test-custody/receipt.json'}
        self.assertEqual(publish(receipt,retained)['verified_frames'],1)
        self.assertEqual(publish(receipt,retained)['verified_frames'],1)
        receipt['frames'][0]['sha256']='changed'
        with self.assertRaisesRegex(ValueError,'postgres_frame_readback_mismatch'):publish(receipt,retained)
        with psycopg.connect(connection()) as db:
            self.assertEqual(db.execute('SELECT count(*) FROM household_video_daft.frames').fetchone()[0],1)
            db.execute('CREATE SCHEMA household_video_index')
            db.execute("CREATE VIEW household_video_index.partitions AS SELECT 'test-asset'::text asset, '"+'a'*64+"'::text source_version")
            db.execute("CREATE VIEW household_video_index.frames AS SELECT 'test-asset'::text asset,'sample'::text sample,20::bigint pts,'1/600'::text time_base,'/accepted/20.jpg'::text frame_path,'accepted-digest'::text frame_digest")
            db.execute('CREATE VIEW household_video_index.observations AS SELECT 1 AS observation')
            db.execute('CREATE TABLE household_video_index.private_data (value text)')
        supplied=os.urandom(16).hex()
        subprocess.run(['/bin/bash',str(Path(__file__).with_name('bootstrap_pg.sh'))],check=True,
            env={**os.environ,'PATH':str(PG)+':'+os.environ['PATH'],'DAFT_PASSWORD':supplied},stdout=subprocess.DEVNULL)
        os.environ.update(PGUSER='household_video_daft',PGPASSWORD=supplied)
        prepare()
        self.assertEqual(native_frames('test-asset','a'*64)[0]['frame_digest'],'accepted-digest')
        self.assertEqual(native_frames('test-asset','b'*64),[])
        with self.assertRaisesRegex(ValueError,'native_source_digest_required'):native_frames('test-asset','queue-fingerprint')
        receipt['frames'][0]['sha256']='frame-digest'
        self.assertEqual(publish(receipt,{'sha256':'role-receipt','committed':'/test-custody/receipt.json'})['verified_frames'],1)
        self.assertEqual(snapshot(),{'producers':[('cuda-nvdec','test-fixture',2,1,2)],'assets':1})
        publish({**receipt,'executor':'second-worker'},{'sha256':'second-producer','committed':'/test-custody/receipt.json'})
        counts=snapshot()
        self.assertEqual(counts['assets'],1)  # The same source on two workers remains one video.
        self.assertEqual(sorted(counts['producers']),[('cuda-nvdec','second-worker',1,1,1),('cuda-nvdec','test-fixture',2,1,2)])
        with psycopg.connect(connection()) as db:
            with self.assertRaises(psycopg.errors.InsufficientPrivilege):
                db.execute('SELECT * FROM household_video_index.private_data')
        with psycopg.connect(connection(True)) as db:
            with self.assertRaises(psycopg.errors.ReadOnlySqlTransaction):
                db.execute('DELETE FROM household_video_daft.frames')


if __name__=='__main__':unittest.main()
