#!/usr/bin/env python3
"""Inspect live discovery plans/indexes without printing media rows or credentials."""
import argparse
import json
import os
from pathlib import Path
import subprocess
from uuid import UUID
from provision_k8s import KUB


def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--people',required=True,help='Comma-separated person UUIDs; passed privately on stdin')
    parser.add_argument('--analyze',action='store_true',help='Measure the actual bounded read-only discovery queries')
    args=parser.parse_args()
    ids=[str(UUID(value)) for value in args.people.split(',')]
    if not 1<=len(ids)<=6:parser.error('expected one to six people')
    os.environ.setdefault('KUBECONFIG',str(Path.home()/'kubeconfig'))
    code='ids='+repr(ids)+'\nanalyze='+repr(args.analyze)+'\n'+'''
import ast,inspect,json,time
from video_summary_service import people_catalog as p
from video_summary_service.api import read_database
source=ast.parse(inspect.getsource(p._candidates))
queries=[n.value for n in ast.walk(source) if isinstance(n,ast.Constant) and isinstance(n.value,str)]
face_query=next(q for q in queries if 'SELECT DISTINCT f.' in q)
def nodes(plan):
 keys=('Node Type','Relation Name','Index Name','Join Type','Plan Rows','Total Cost','Plan Width','Actual Rows','Actual Total Time','Heap Fetches','Shared Hit Blocks','Shared Read Blocks')
 return [{k:plan[k] for k in keys if k in plan}]+[x for child in plan.get('Plans',[]) for x in nodes(child)]
def metadata(db,names):
 indexes=db.execute("SELECT tablename,indexname,indexdef FROM pg_indexes WHERE schemaname='public' AND tablename=ANY(%s) ORDER BY 1,2",(names,)).fetchall()
 relations=db.execute("SELECT c.relname,c.relkind,c.reltuples,c.relpages FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public' AND c.relname=ANY(%s)",(names,)).fetchall()
 columns=db.execute("SELECT table_name,column_name,data_type FROM information_schema.columns WHERE table_schema='public' AND table_name=ANY(%s) ORDER BY 1,ordinal_position",(names,)).fetchall()
 return {'relations':relations,'indexes':indexes,'columns':columns}
with p.immich_reader() as db:
 print(json.dumps({'component':'current_face_assignments',**metadata(db,['asset_face','person','asset'])}),flush=True)
 plan=db.execute('EXPLAIN (FORMAT JSON) '+face_query,(ids,)).fetchone()[0][0]['Plan']
 print(json.dumps({'component':'current_face_assignments','plan':nodes(plan)}),flush=True)
 if analyze:
  started=time.monotonic()
  try:faces=db.execute(face_query,(ids,)).fetchall()
  except Exception as error:
   print(json.dumps({'component':'current_face_assignments','error_type':type(error).__name__,'seconds':time.monotonic()-started}),flush=True);raise SystemExit(1)
  print(json.dumps({'component':'current_face_assignments','returned_pairs':len(faces),'seconds':time.monotonic()-started}),flush=True)
with read_database('8s') as db:
 print(json.dumps({'component':'retained_frame_candidates',**metadata(db,['household_video_native_face_frames'])}),flush=True)
 if analyze:
  query=next(q for q in queries if 'jsonb_to_recordset' in q)
  pairs=json.dumps([{'frame_asset':asset,'person_id':person} for asset,person in faces])
  plan=db.execute('EXPLAIN (FORMAT JSON) '+query,(pairs,len(ids),p.MAX_CANDIDATES+1)).fetchone()[0][0]['Plan']
  print(json.dumps({'component':'retained_frame_candidates','plan':nodes(plan)}),flush=True)
  started=time.monotonic()
  try:
   actual=db.execute('EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) '+query,(pairs,len(ids),p.MAX_CANDIDATES+1)).fetchone()[0][0]
  except Exception as error:
   print(json.dumps({'component':'retained_frame_candidates','error_type':type(error).__name__,'seconds':time.monotonic()-started}),flush=True);raise SystemExit(1)
  print(json.dumps({'component':'retained_frame_candidates','seconds':time.monotonic()-started,'execution_ms':actual['Execution Time'],'actual_plan':nodes(actual['Plan'])}),flush=True)
'''
    subprocess.run(KUB+['exec','-i','-n','video-summary','deploy/video-summary','-c','reader','--','python','-'],input=code,text=True,check=True)


if __name__=='__main__':main()
