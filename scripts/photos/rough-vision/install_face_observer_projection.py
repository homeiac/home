"""Measure receipt size, install and verify the typed face observer projection."""
import argparse
import json
from pathlib import Path
import shlex
import subprocess
import sys

import query_video_example  # Makes the inventoried Piglet transport importable.
from start_handoff import ssh

REMOTE = r"""
import json,re,subprocess,sys,time
p=json.load(sys.stdin)
unit=subprocess.check_output(['systemctl','show','household-video-face-backfill.service','-p','ExecStart','--value'],text=True)
release=re.search(r'/usr/bin/python3 (\S+)/face_backfill.py ',unit)[1]
sys.path.insert(0,release)
from source_inputs import database

def page_assets(db, offset):
    return [row[0] for row in db.execute(
        'SELECT asset FROM household_video_index.partition_data ORDER BY asset OFFSET %s LIMIT 48',(offset,)
    ).fetchall()]

def json_sizes():
    pages=[]
    for offset in (0,480,960):
        with database() as db:
            db.execute('SET TRANSACTION READ ONLY')
            db.execute("SET LOCAL statement_timeout='35s'")
            assets=page_assets(db,offset)
            start=time.monotonic()
            row=db.execute('''
                SELECT count(*),round(avg(pg_column_size(evidence))),
                       max(pg_column_size(evidence)),sum(pg_column_size(evidence)),
                       round(avg(octet_length(evidence::text))),max(octet_length(evidence::text)),
                       sum(octet_length(evidence::text))
                FROM (
                    SELECT DISTINCT ON (f.asset,f.sample_id) f.evidence
                    FROM public.household_video_native_face_frames f
                    JOIN household_video_index.partition_data i
                      ON f.asset=i.asset AND f.evidence->>'source_sha256'=i.source_version
                    WHERE f.asset=ANY(%s)
                    ORDER BY f.asset,f.sample_id,f.observed DESC,f.source_version DESC
                ) current
            ''',(assets,)).fetchone()
            names=('receipts','mean_stored_bytes','max_stored_bytes','total_stored_bytes',
                   'mean_json_text_bytes','max_json_text_bytes','total_json_text_bytes')
            pages.append({'asset_offset':offset,**{name:int(value or 0) for name,value in zip(names,row)},
                          'seconds':round(time.monotonic()-start,3)})
    return pages

def backfill():
    cursor=('','','')
    inserted=0
    with database() as db:
        db.autocommit=True
        while True:
            for attempt in range(5):
                try:
                    with db.transaction():
                        db.execute("SET LOCAL lock_timeout='4s'")
                        db.execute("SET LOCAL statement_timeout='45s'")
                        rows=db.execute('''
                            WITH page AS MATERIALIZED (
                                SELECT asset,source_version,sample_id
                                FROM public.household_video_native_face_frames
                                WHERE (asset,source_version,sample_id)>(%s,%s,%s)
                                ORDER BY asset,source_version,sample_id LIMIT 768
                            ), copied AS (
                                INSERT INTO public.household_video_face_observer
                                SELECT f.asset,f.source_version,f.sample_id,f.evidence->>'source_sha256',f.observed,
                                       f.evidence->'native'->>'bridge',
                                       coalesce(f.evidence->'native'->>'upload_created'='true',false),
                                       public.household_video_face_observer_complete(f.evidence)
                                FROM page JOIN public.household_video_native_face_frames f USING(asset,source_version,sample_id)
                                WHERE NOT EXISTS (SELECT FROM public.household_video_face_observer s
                                   WHERE (s.asset,s.source_version,s.sample_id)=(f.asset,f.source_version,f.sample_id))
                                FOR KEY SHARE OF f
                                ON CONFLICT DO NOTHING RETURNING 1
                            )
                            SELECT asset,source_version,sample_id,(SELECT count(*) FROM copied)
                            FROM page ORDER BY asset DESC,source_version DESC,sample_id DESC LIMIT 1
                        ''',cursor).fetchone()
                    break
                except Exception as error:
                    if getattr(error,'sqlstate',None) not in ('55P03','57014') or attempt==4:
                        raise
                    time.sleep(attempt+1)
            if rows is None:
                return inserted
            cursor=rows[:3]
            inserted+=rows[3]

def compare():
    pages=[]
    for offset in (0,480,960):
        with database() as db:
            db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
            db.execute("SET LOCAL statement_timeout='35s'")
            assets=page_assets(db,offset)
            def timed(query):
                start=time.monotonic()
                rows=db.execute(query,(assets,)).fetchall()
                return sorted(rows,key=lambda row:(row[0],row[1])),round(time.monotonic()-start,3)
            old,before=timed(p['legacy'])
            fresh,after=timed(p['projection'])
            if fresh!=old:
                raise ValueError('projection_receipt_parity_failed_on_page_'+str(offset))
            pages.append({'asset_offset':offset,'matching_rows':len(old),
                          'legacy_seconds':before,'projection_seconds':after})
    return pages

if p['mode']=='status':
    with database() as db:
        db.execute('SET TRANSACTION READ ONLY')
        db.execute("SET LOCAL statement_timeout='10s'")
        ready=db.execute("SELECT obj_description(to_regclass('public.household_video_face_observer'),'pg_class')").fetchone()[0]
        rows=db.execute('SELECT count(*) FROM public.household_video_face_observer').fetchone()[0]
        estimate=db.execute("SELECT reltuples::bigint FROM pg_class WHERE oid='public.household_video_native_face_frames'::regclass").fetchone()[0]
    print(json.dumps({'projected_receipts':rows,'source_receipts_estimated':estimate,
                      'ready':ready=='native-face-observer-projection-v1-ready'}))
elif p['mode']=='sizes':
    print(json.dumps({'pages':json_sizes()}))
elif p['mode']=='verify':
    print(json.dumps({'pages':compare()}))
else:
    with database() as db:
        db.execute(p['ddl'])
    inserted=backfill()
    pages=compare()
    with database() as db:
        db.execute("SET LOCAL statement_timeout='45s'")
        missing=db.execute('''
            SELECT EXISTS(SELECT FROM public.household_video_native_face_frames f
                WHERE NOT EXISTS(SELECT FROM public.household_video_face_observer s
                  WHERE (f.asset,f.source_version,f.sample_id)=(s.asset,s.source_version,s.sample_id)))
        ''').fetchone()[0]
        if missing:
            raise ValueError('projection_missing_source_receipts')
        db.execute("COMMENT ON TABLE public.household_video_face_observer IS 'native-face-observer-projection-v1-ready'")
        size=db.execute("SELECT pg_total_relation_size('public.household_video_face_observer')").fetchone()[0]
    print(json.dumps({'installed':True,'copied_existing_receipts':inserted,'total_projection_bytes':size,
                      'pages':pages}))
"""


def main() -> None:
    """Run read-only size or equivalence checks, or apply the additive projection."""
    parser=argparse.ArgumentParser(description=__doc__)
    mode=parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--sizes',action='store_true')
    mode.add_argument('--status',action='store_true')
    mode.add_argument('--verify',action='store_true')
    mode.add_argument('--apply',action='store_true')
    args=parser.parse_args()
    module=Path(__file__).resolve().parent
    sys.path.insert(0,str(module.parent/'mmaction2-library'))
    from face_backfill import LEGACY_OBSERVER_LINKS, OBSERVER_LINKS
    selected=next(name for name in ('sizes','status','verify','apply') if getattr(args,name))
    packet={'mode':selected,
            'legacy':LEGACY_OBSERVER_LINKS,'projection':OBSERVER_LINKS,
            'ddl':(module/'face_observer_projection.sql').read_text()}
    command=ssh('pumped-piglet')+[shlex.join(['/usr/bin/python3','-c',REMOTE])]
    result=subprocess.run(command,input=json.dumps(packet),text=True,capture_output=True,timeout=900)
    if result.returncode:
        raise SystemExit((result.stderr or 'projection operation failed')[-1200:])
    print(json.dumps(json.loads(result.stdout),indent=2))


if __name__=='__main__':
    main()
