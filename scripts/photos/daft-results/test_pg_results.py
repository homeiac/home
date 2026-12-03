"""Exercise Daft's real PG connector, atomic replay, and read-only native input."""
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import psycopg
from pg_results import configure_from_server, connection, native_frames, prepare, publish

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
        supplied=os.urandom(16).hex()+':\\'
        (self.root/'pg_service.conf').write_text('[photo_pipeline]\nhost=127.0.0.1\nport='+str(self.port)+'\ndbname=postgres\nuser=postgres\n')
        escaped=supplied.replace('\\','\\\\').replace(':','\\:')
        (self.root/'pgpass').write_text('*:*:*:*:'+escaped+'\n')
        class Files:
            def open(inner,path,mode):return (self.root/Path(path).name).open(mode)
        configure_from_server(Files())
        self.assertEqual(os.environ['PGPASSWORD'],supplied)
        self.assertNotIn('PGSERVICEFILE',os.environ)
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
            db.execute("CREATE VIEW household_video_index.partitions AS SELECT 'test-asset'::text asset, 'version-1'::text source_version")
            db.execute("CREATE VIEW household_video_index.frames AS SELECT 'test-asset'::text asset,'sample'::text sample,20::bigint pts,'1/600'::text time_base,'/accepted/20.jpg'::text frame_path,'accepted-digest'::text frame_digest")
        self.assertEqual(native_frames('test-asset','version-1')[0]['frame_digest'],'accepted-digest')
        self.assertEqual(native_frames('test-asset','other-version'),[])
        with psycopg.connect(connection(True)) as db:
            with self.assertRaises(psycopg.errors.ReadOnlySqlTransaction):
                db.execute('DELETE FROM household_video_daft.frames')


if __name__=='__main__':unittest.main()
