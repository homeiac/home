"""Incremental PostgreSQL projection of verified native video partitions.

Only the new video's delta and retained-frame metadata cross the wire. The
existing Kubernetes credential stays on the coordinator; PG credentials stay in
its existing pod. COPY input is escaped text, never executable producer SQL.
"""
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile

SCHEMA = 'household_video_index'
COLUMNS = {
    'partitions': ('asset','source_version','evidence_key','manifest','payload_digest','samples','occurrences','supported','access_state'),
    'provenance': ('asset','binding_digest','policy'),
    'observations': ('asset','occurrence','sample','track','time','pts','time_base','origin_pts','binding','pose','wrist_speed','frame_path','frame_digest','landmarks'),
    'frames': ('asset','sample','pts','time_base','origin_pts','frame_path','frame_digest','metadata'),
}
DATA = {'partitions':'partition_data','provenance':'provenance_data','observations':'observation_data','frames':'frame_data'}
EVENT_COLUMNS = ('event','asset','source_version','profile','attempt','output_sha256','descriptor_sha256','accepted_at')


def literal(value):
    if value is None:
        return 'NULL'
    text = str(value)
    if '\0' in text:
        raise ValueError('sql_nul')
    return "'" + text.replace("'", "''") + "'"


def field(value):
    if value is None:
        return r'\N'
    return str(value).replace('\\', r'\\').replace('\t', r'\t').replace('\n', r'\n').replace('\r', r'\r')


def copy_rows(stream, table, columns, rows):
    stream.write('COPY '+table+' ('+','.join('"'+c+'"' for c in columns)+') FROM STDIN;\n')
    count = 0
    for row in rows:
        if len(row) != len(columns):
            raise ValueError('copy_shape')
        stream.write('\t'.join(field(v) for v in row)+'\n')
        count += 1
    stream.write('\\.\n')
    return count


def frame_rows(asset, manifest, expected_digest):
    manifest = Path(manifest)
    doc = json.loads(manifest.read_bytes())
    payload = doc['payload']
    if doc['sha256'] != expected_digest or hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest() != expected_digest:
        raise ValueError('frame_manifest_digest')
    for sample in payload['samples']:
        path = (manifest.parent / sample['file']).resolve()
        # Retained native frames may be siblings of the manifest directory.
        # This records the already accepted reference; it never opens that path.
        yield (asset,sample['id'],sample.get('pts'),sample.get('time_base'),sample.get('origin_pts'),
               str(path),sample['sha256'],json.dumps(sample,sort_keys=True))


class Postgres:
    def __init__(self, command=None, connection_factory=None):
        # A command is retained only for the disposable compatibility fixtures.
        self.command=command;self.connection_factory=connection_factory

    def run(self, stream):
        stream.seek(0)
        if self.command is not None:
            result=subprocess.run(self.command,stdin=stream,capture_output=True,text=True)
            if result.returncode:
                errors=[line[:300] for line in result.stderr.splitlines() if line.startswith(('ERROR:','FATAL:'))]
                raise RuntimeError('postgres_index:'+';'.join(errors or ['connection_or_sql_failed']))
            # json_agg(composite rows) may contain literal formatting newlines.
            return [json.loads(result.stdout)] if result.stdout.strip() else []
        from pg_client import execute
        if self.connection_factory is None:
            site=os.environ.get('VIDEO_PG_CLIENT_SITE','/var/lib/household-video/coordinator-v1/pg-client/current')
            sys.path.insert(0,site)
            import psycopg
            os.environ.setdefault('PGSERVICEFILE','/etc/photo-enrichment/pg_service.conf')
            os.environ.setdefault('PGPASSFILE','/etc/photo-enrichment/pgpass')
            factory=lambda:psycopg.connect(service='photo_pipeline',autocommit=True,connect_timeout=10)
        else:factory=self.connection_factory
        try:
            with factory() as connection:return execute(connection,stream)
        except Exception as exc:
            raise RuntimeError('postgres_index:'+type(exc).__name__+':'+str(exc).splitlines()[0]) from exc

    def sql(self, statement):
        with tempfile.TemporaryFile(mode='w+', encoding='utf-8') as stream:
            stream.write('SET standard_conforming_strings=on;\n'+statement+'\n')
            values = self.run(stream)
        return values[-1] if values else None

    def ready(self):
        value = self.sql('SELECT row_to_json(s) FROM '+SCHEMA+'.state s WHERE id=1;')
        if not value or not value['ready']:
            raise ValueError('postgres_baseline_not_ready')
        return value

    def assets(self):
        return set(self.sql("SELECT coalesce(json_agg(asset),'[]') FROM "+SCHEMA+'.partitions;'))

    def event(self, event):
        return self.sql('SELECT row_to_json(e) FROM '+SCHEMA+'.events e WHERE event='+literal(event)+';')

    def import_delta(self, row, delta, manifest):
        """Commit one complete partition as unconfirmed; replay is exact/idempotent."""
        event,asset,version,profile,attempt,output,descriptor,pin,accepted = (
            row[0],row[1],row[2],row[3],row[4],row[5],row[6],row[7],row[8])
        values = (event,asset,version,profile,attempt,output,pin,accepted)
        with closing(sqlite3.connect(Path(delta).as_uri()+'?mode=ro',uri=True)) as db, \
             tempfile.TemporaryFile(mode='w+', encoding='utf-8') as stream:
            stream.write('BEGIN; SET LOCAL standard_conforming_strings=on;\n')
            stream.write('CREATE TEMP TABLE incoming_events (LIKE '+SCHEMA+'.events INCLUDING DEFAULTS) ON COMMIT DROP;\n')
            copy_rows(stream,'incoming_events',EVENT_COLUMNS,[values])
            for table in COLUMNS:
                stream.write('CREATE TEMP TABLE incoming_'+table+' (LIKE '+SCHEMA+'.'+DATA[table]+') ON COMMIT DROP;\n')
                if table == 'frames':
                    rows = frame_rows(asset,manifest,db.execute('SELECT payload_digest FROM partitions WHERE asset=?',(asset,)).fetchone()[0])
                else:
                    actual = tuple(v[1] for v in db.execute('PRAGMA table_info('+table+')'))
                    if actual != COLUMNS[table]:
                        raise ValueError('delta_schema')
                    if db.execute('SELECT 1 FROM '+table+' WHERE asset IS NULL OR asset<>? LIMIT 1',(asset,)).fetchone():
                        raise ValueError('delta_asset_scope')
                    rows = db.execute('SELECT * FROM '+table)
                copy_rows(stream,'incoming_'+table,COLUMNS[table],rows)
            if db.execute('SELECT count(*) FROM partitions').fetchone()[0] != 1:
                raise ValueError('delta_partition_count')
            # Fence only a competing publication of this same asset, never other videos.
            stream.write('SELECT pg_advisory_xact_lock(hashtextextended('+literal(asset)+',0));\n')
            equality = ' AND '.join('e.'+c+' IS NOT DISTINCT FROM i.'+c for c in EVENT_COLUMNS)
            stream.write("DO $$ BEGIN IF EXISTS(SELECT 1 FROM "+SCHEMA+".events e JOIN incoming_events i USING(event) WHERE NOT ("+equality+")) THEN RAISE EXCEPTION 'event_replay_conflict'; END IF; END $$;\n")
            # Any existing baseline/replayed partition must be semantically identical.
            for table in COLUMNS:
                cols=','.join('"'+c+'"' for c in COLUMNS[table]);target=SCHEMA+'.'+DATA[table]
                stream.write("DO $$ BEGIN IF EXISTS(SELECT 1 FROM "+SCHEMA+".partition_data WHERE asset="+literal(asset)+") AND EXISTS((SELECT "+cols+' FROM '+target+' WHERE asset='+literal(asset)+' EXCEPT ALL SELECT '+cols+' FROM incoming_'+table+') UNION ALL (SELECT '+cols+' FROM incoming_'+table+' EXCEPT ALL SELECT '+cols+' FROM '+target+' WHERE asset='+literal(asset)+")) THEN RAISE EXCEPTION 'partition_replay_conflict'; END IF; END $$;\n")
            stream.write('INSERT INTO '+SCHEMA+'.events ('+','.join(EVENT_COLUMNS)+') SELECT '+','.join(EVENT_COLUMNS)+' FROM incoming_events ON CONFLICT(event) DO NOTHING;\n')
            stream.write('INSERT INTO '+SCHEMA+'.partition_data ('+','.join(COLUMNS['partitions'])+',introduced_event) SELECT '+','.join(COLUMNS['partitions'])+','+literal(event)+' FROM incoming_partitions ON CONFLICT(asset) DO NOTHING;\n')
            for table in ('provenance','observations','frames'):
                cols=','.join('"'+c+'"' for c in COLUMNS[table])
                stream.write('INSERT INTO '+SCHEMA+'.'+DATA[table]+' ('+cols+') SELECT '+cols+' FROM incoming_'+table+' ON CONFLICT DO NOTHING;\n')
            stream.write('COMMIT; SELECT row_to_json(e) FROM '+SCHEMA+'.events e WHERE event='+literal(event)+';\n')
            return self.run(stream)[-1]

    def confirm(self, event, pin):
        return self.sql('UPDATE '+SCHEMA+'.events SET confirmed=true WHERE event='+literal(event)+' AND descriptor_sha256='+literal(pin)+' RETURNING row_to_json(events.*);')

    def query_asset(self, asset):
        return self.sql("SELECT json_build_object('partition',(SELECT row_to_json(p) FROM "+SCHEMA+'.partitions p WHERE asset='+literal(asset)+"),'frames',(SELECT coalesce(json_agg(f),'[]') FROM "+SCHEMA+'.frames f WHERE asset='+literal(asset)+"),'observations',(SELECT count(*) FROM "+SCHEMA+'.observations WHERE asset='+literal(asset)+"),'frame_inventory',(SELECT json_build_object('expected',p.samples,'stored',(SELECT count(*) FROM "+SCHEMA+".frames f WHERE f.asset=p.asset),'complete',p.samples=(SELECT count(*) FROM "+SCHEMA+".frames f WHERE f.asset=p.asset),'canonical_manifest',p.manifest) FROM "+SCHEMA+'.partitions p WHERE p.asset='+literal(asset)+'));')

    def bootstrap(self, database, revision, digest, schema_file):
        """One-time immutable SQLite import; the old indexer remains live."""
        with closing(sqlite3.connect(Path(database).as_uri()+'?mode=ro',uri=True)) as db, \
             tempfile.TemporaryFile(mode='w+', encoding='utf-8') as stream:
            stream.write('BEGIN; SET LOCAL standard_conforming_strings=on;\n')
            stream.write(Path(schema_file).read_text()+'\n')
            stream.write("DO $$ BEGIN IF EXISTS(SELECT 1 FROM "+SCHEMA+".state) OR EXISTS(SELECT 1 FROM "+SCHEMA+".partition_data) THEN RAISE EXCEPTION 'baseline_already_present'; END IF; END $$;\n")
            counts={}
            for table in ('partitions','provenance','observations'):
                if tuple(v[1] for v in db.execute('PRAGMA table_info('+table+')')) != COLUMNS[table]:
                    raise ValueError('baseline_schema')
                counts[table]=copy_rows(stream,SCHEMA+'.'+DATA[table],COLUMNS[table],db.execute('SELECT * FROM '+table))
            # Baseline rows already carry verified retained-frame references. Do
            # not reread every historical manifest just to duplicate metadata.
            # Frames with no observation remain in their canonical manifest;
            # report that coverage explicitly instead of gating index cutover.
            def frames():
                for row in db.execute('SELECT DISTINCT asset,sample,pts,time_base,origin_pts,frame_path,frame_digest FROM observations'):
                    yield (*row,json.dumps({'source':'verified_sqlite_snapshot','coverage':'observed_samples_only'}))
            counts['frames']=copy_rows(stream,SCHEMA+'.frame_data',COLUMNS['frames'],frames())
            counts['frames_expected']=db.execute('SELECT coalesce(sum(samples),0) FROM partitions').fetchone()[0]
            counts['frame_inventory']='observed_legacy_samples; canonical manifests retained'
            stream.write('INSERT INTO '+SCHEMA+'.state VALUES(1,'+literal(revision)+','+literal(digest)+','+literal(json.dumps(counts))+'::jsonb,true,now());\n')
            stream.write('COMMIT; SELECT row_to_json(s) FROM '+SCHEMA+'.state s;\n')
            result=self.run(stream)[-1]
        return result
