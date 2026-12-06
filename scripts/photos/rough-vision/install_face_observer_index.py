"""Measure and install the face observer's current-source lookup index."""
import argparse
import json
import shlex
import subprocess

import query_video_example  # Adds the existing protected transport path.
from start_handoff import ssh

INDEX_NAME = 'household_video_face_observer_source_idx'
DDL = f"""
CREATE INDEX CONCURRENTLY {INDEX_NAME}
ON public.household_video_native_face_frames
   (asset, (evidence->>'source_sha256'), sample_id, observed DESC)
"""
PROGRAM = r'''
import hashlib,json,pathlib,re,subprocess,sys
p=json.load(sys.stdin)
unit=subprocess.check_output(['systemctl','show','household-video-face-backfill.service','-p','ExecStart','--value'],text=True)
path=re.search(r'/usr/bin/python3 (\S+)/face_backfill.py ',unit)[1]
sys.path.insert(0,path)
from source_inputs import database

def measurements():
 with database() as db:
  db.execute('SET TRANSACTION READ ONLY')
  db.execute("SET LOCAL statement_timeout='10s'")
  # A fixed page with many receipts exercises the index rather than empty sources.
  assets=[r[0] for r in db.execute("""SELECT asset FROM public.household_video_native_face_frames
     GROUP BY asset ORDER BY count(*) DESC, asset LIMIT 96""").fetchall()]
  plan=db.execute('EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) '+p['query'],(assets,)).fetchone()[0][0]
  uses=[]
  def visit(node):
   if node.get('Index Name'):uses.append(node['Index Name'])
   for child in node.get('Plans',[]):visit(child)
  visit(plan['Plan'])
 return {'page_sha256':hashlib.sha256(json.dumps(assets).encode()).hexdigest(),'indexes_used':sorted(set(uses)),
         'seconds':plan['Execution Time']/1000,'rows':plan['Plan']['Actual Rows']}

def index_state():
 with database() as db:
  db.execute('SET TRANSACTION READ ONLY')
  return db.execute("""SELECT ix.indisvalid,ix.indisready,pg_relation_size(ic.oid),pg_get_indexdef(ic.oid),
       ic.relam=(SELECT oid FROM pg_am WHERE amname='btree'),
       ix.indrelid='public.household_video_native_face_frames'::regclass
      FROM pg_class ic JOIN pg_namespace ns ON ns.oid=ic.relnamespace
      JOIN pg_index ix ON ix.indexrelid=ic.oid WHERE ns.nspname='public' AND ic.relname=%s""",(p['name'],)).fetchone()

def timed_measurements():
 try:
  return measurements()
 except Exception as error:
  if type(error).__name__!='QueryCanceled':raise
  return {'error':'QueryCanceled','statement_limit_seconds':10}

def build_progress():
 with database() as db:
  db.execute('SET TRANSACTION READ ONLY')
  progress=db.execute("""SELECT phase,lockers_total,lockers_done,blocks_total,blocks_done
    FROM pg_stat_progress_create_index
    WHERE relid='public.household_video_native_face_frames'::regclass""").fetchall()
  waits=db.execute("""SELECT builder.wait_event_type,builder.wait_event,blocker.state,
      blocker.wait_event_type,blocker.wait_event,
      extract(epoch FROM clock_timestamp()-blocker.xact_start)::integer AS transaction_seconds
    FROM pg_stat_activity builder
    LEFT JOIN LATERAL unnest(pg_blocking_pids(builder.pid)) AS blocked_by(pid) ON true
    LEFT JOIN pg_stat_activity blocker ON blocker.pid=blocked_by.pid
    WHERE builder.pid<>pg_backend_pid() AND builder.query LIKE %s""",('%INDEX CONCURRENTLY%'+p['name']+'%',)).fetchall()
 return {'phases':progress,'waits':waits}

existing=index_state()
if p['status_only']:
 print(json.dumps({'index':existing,'build_progress':build_progress()}))
 sys.exit(0)
before=timed_measurements()
if p['apply']:
 if existing:
  normalized=re.sub(r'[\s()]','',existing[3]).replace('::text','')
  if not (existing[4] and existing[5] and normalized.endswith("asset,evidence->>'source_sha256',sample_id,observedDESC")):
   raise ValueError('existing_face_index_definition_conflict')
 with database() as db:
  db.autocommit=True
  db.execute("SET lock_timeout='40s'")
  db.execute("SET statement_timeout='180s'")
  if existing and not (existing[0] and existing[1]):
   db.execute('DROP INDEX CONCURRENTLY public.'+p['name'])
  if not existing or not (existing[0] and existing[1]):
   db.execute(p['ddl'])
final=index_state()
if p['apply'] and (not final or not all(final[:2])):
 raise ValueError('face_observer_index_not_valid')
after=timed_measurements() if p['apply'] else None
print(json.dumps({'before':before,'after':after,'index':final}))
'''


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--apply',action='store_true')
    mode.add_argument('--status-only',action='store_true')
    args = parser.parse_args()
    import sys
    from pathlib import Path
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'mmaction2-library'))
    from face_backfill import OBSERVER_LINKS
    packet = {'apply':args.apply,'status_only':args.status_only,'query':OBSERVER_LINKS,'name':INDEX_NAME,'ddl':DDL}
    command = ssh('pumped-piglet')+[shlex.join(['/usr/bin/python3','-c',PROGRAM])]
    try:
        result = subprocess.run(command,input=json.dumps(packet),text=True,
                                capture_output=True,check=True,timeout=420)
    except subprocess.CalledProcessError as error:
        raise SystemExit((error.stderr or 'index check failed')[-1400:]) from None
    print(json.dumps(json.loads(result.stdout),indent=2))


if __name__ == '__main__':
    main()
