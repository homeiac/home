"""Daft PostgreSQL input and isolated supplemental GPU-frame publication.

The native index views remain read-only. Supplemental rows are not native
completion or model observations and never acknowledge its canonical outbox.
"""
import json
import os
from pathlib import Path
import tempfile
from urllib.parse import quote, urlencode

import daft
from daft.catalog import Catalog
import psycopg

TABLE='household_video_daft.frames'


def configure_from_server(sftp):
    """Resolve Piglet's existing libpq credentials entirely inside the driver."""
    with tempfile.TemporaryDirectory(prefix='daft-pg-') as folder:
        for name in ('pg_service.conf','pgpass'):
            with sftp.open('/etc/photo-enrichment/'+name,'rb') as source:
                path=Path(folder)/name
                fd=os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
                with os.fdopen(fd,'wb') as target:target.write(source.read())
        saved={key:os.environ.get(key) for key in ('PGSERVICEFILE','PGPASSFILE')}
        try:
            os.environ['PGSERVICEFILE']=str(Path(folder)/'pg_service.conf')
            os.environ['PGPASSFILE']=str(Path(folder)/'pgpass')
            with psycopg.connect(service='photo_pipeline',passfile=str(Path(folder)/'pgpass'),connect_timeout=10) as db:
                os.environ.update(PGHOST=db.info.host,PGPORT=str(db.info.port),PGDATABASE=db.info.dbname,
                    PGUSER=db.info.user,PGPASSWORD=db.pgconn.password.decode())
                os.environ['PGSSLMODE']=db.info.get_parameters().get('sslmode','prefer')
        finally:
            for key,value in saved.items():
                if value is None:os.environ.pop(key,None)
                else:os.environ[key]=value


def connection(read_only=False):
    """Use existing pod-injected credentials without exposing a connection URI."""
    options={'connect_timeout':'10'}
    if os.environ.get('PGSSLMODE'):options['sslmode']=os.environ['PGSSLMODE']
    if read_only:options['options']='-c default_transaction_read_only=on'
    return ('postgresql://'+quote(os.environ['PGUSER'],safe='')+':'+quote(os.environ['PGPASSWORD'],safe='')+
        '@'+os.environ['PGHOST']+':'+str(int(os.environ.get('PGPORT','5432')))+
        '/'+quote(os.environ['PGDATABASE'],safe='')+'?'+urlencode(options,quote_via=quote))


def native_frames(asset,version):
    """Read this exact source's accepted frames through the official connector."""
    with psycopg.connect(connection(True)) as db:
        if db.execute("SELECT to_regclass('household_video_index.frames')").fetchone()[0] is None:
            return None  # Baseline publication is still in progress.
    catalog=Catalog.from_postgres(connection(True),extensions=[])
    partitions=catalog.get_table('household_video_index.partitions').read()
    matches=partitions.where((partitions['asset']==asset)&(partitions['source_version']==version)).select('asset').to_arrow().to_pylist()
    if not matches:return []
    frames=catalog.get_table('household_video_index.frames').read()
    return frames.where(frames['asset']==asset).select('asset','sample','pts','time_base','frame_path','frame_digest').to_arrow().to_pylist()


def prepare():
    """Create only Daft's supplemental relation; never modify native tables."""
    with psycopg.connect(connection()) as db:
        db.execute('CREATE SCHEMA IF NOT EXISTS household_video_daft')
        db.execute('''CREATE TABLE IF NOT EXISTS household_video_daft.frames (
          asset text NOT NULL, source_version text NOT NULL, profile text NOT NULL,
          receipt_sha256 text NOT NULL, pts bigint NOT NULL, time_base text NOT NULL,
          frame_path text NOT NULL, frame_digest text NOT NULL,
          is_key_frame boolean NOT NULL, interval_sample boolean NOT NULL,
          backend text NOT NULL, executor text NOT NULL,
          native_accepted boolean NOT NULL CHECK(native_accepted=false),
          metadata text NOT NULL, PRIMARY KEY(receipt_sha256,pts))''')


def publish(receipt,retained):
    """Atomically append one validated receipt, or verify an exact prior replay."""
    rows=[]
    for frame in receipt['frames']:
        rows.append({'asset':receipt['asset'],'source_version':receipt['source_version'],
            'profile':receipt['profile'],'receipt_sha256':retained['sha256'],
            'pts':frame['pts'],'time_base':frame['time_base'],
            'frame_path':str(Path(retained['committed']).parent/frame['file']),
            'frame_digest':frame['sha256'],'is_key_frame':frame['is_key_frame'],
            'interval_sample':frame['interval_sample'],'backend':receipt['backend'],
            'executor':receipt['executor'],'native_accepted':False,
            'metadata':json.dumps({'frame':frame,'geometry':receipt['geometry'],
                'source_sha256':receipt['source_sha256'],'code_sha256':receipt['code_sha256'],
                'hardware_decode':receipt['hardware_decode'],'model_calls':0},sort_keys=True)})
    catalog=Catalog.from_postgres(connection(),extensions=[])
    table=catalog.get_table(TABLE)
    def readback():
        df=table.read()
        return df.where(df['receipt_sha256']==retained['sha256']).to_arrow().to_pylist()
    existing=readback()
    if not existing:
        try:table.append(daft.from_pylist(rows))
        except psycopg.errors.UniqueViolation:
            # A concurrent identical retry may have committed first.
            pass
    actual=readback()
    normalize=lambda values:sorted(values,key=lambda row:row['pts'])
    if normalize(actual)!=normalize(rows):raise ValueError('postgres_frame_readback_mismatch')
    return {'table':TABLE,'verified_frames':len(actual),'native_accepted':False}
