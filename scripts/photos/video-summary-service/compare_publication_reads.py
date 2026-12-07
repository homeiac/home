#!/usr/bin/env python3
"""Compare bounded read-only evidence queries; emit timings without media content."""
import argparse
import json
import os
from pathlib import Path
import subprocess
from provision_k8s import KUB

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--cases',type=Path,required=True)
p.add_argument('--limit',type=int,default=2)
p.add_argument('--catalog',action='store_true')
p.add_argument('--settings',nargs='+',choices=['default','hash'],default=['default'])
a=p.parse_args()
os.environ.setdefault('KUBECONFIG',str(Path.home()/'kubeconfig'))
pods=json.loads(subprocess.check_output(KUB+['get','pods','-n','video-summary','-l','app=video-summary-publisher','-o','json']))['items']
running=[p for p in pods if p['status']['phase']=='Running']
if len(running)!=1:raise SystemExit('Exactly one running publisher is required.')
assets=[c['asset'] for c in json.loads(a.cases.read_bytes())][:a.limit]
code='assets='+repr(assets)+'\nsettings='+repr(a.settings)+'\ncatalog='+repr(a.catalog)+'\nlimit='+repr(a.limit)+'\n'+r'''
import json,time
from video_summary_service import api,reader,publications
class Capture:
 def execute(self,sql,params):self.sql=sql;self.params=params;return self
 def fetchall(self):return []
def expensive(n):
 out=[]
 if n.get('Actual Total Time',0)>100:
  out.append({k:n[k] for k in ('Node Type','Relation Name','Actual Total Time','Actual Loops','Actual Rows','Rows Removed by Filter','Shared Read Blocks','Shared Hit Blocks') if k in n})
 for child in n.get('Plans',[]):out.extend(expensive(child))
 return out
if catalog:assets=[r['asset'] for r in api.query_catalog('all',None)][:limit]
for i,asset in enumerate(assets,1):
 for setting in settings:
  stage='query';start=time.monotonic()
  try:
   with api.read_database('20s') as db:
    if setting=='hash':
     db.execute('SET LOCAL enable_nestloop=off');db.execute('SET LOCAL jit=off')
    rows=reader.by_video(db,api.SCHEMA,asset)
   elapsed=time.monotonic()-start
   stage='immich';start=time.monotonic();api.enrich(rows);immich=time.monotonic()-start
   stage='gps';start=time.monotonic()
   with api.read_database('8s') as db:api.gps_enrichment(db,rows)
   print(json.dumps({'case':i,'setting':setting,'query_seconds':round(elapsed,3),'immich_seconds':round(immich,3),'gps_seconds':round(time.monotonic()-start,3),'rows':len(rows),'key':publications.key(rows[0]) if len(rows)==1 else None}),flush=True)
  except Exception as exc:print(json.dumps({'case':i,'setting':setting,'stage':stage,'seconds':round(time.monotonic()-start,3),'error':type(exc).__name__}),flush=True)
 c=Capture();reader.by_video(c,api.SCHEMA,asset)
 try:
  with api.read_database('20s') as db:
   if settings[-1]=='hash':
    db.execute('SET LOCAL enable_nestloop=off');db.execute('SET LOCAL jit=off')
   plan=db.execute('EXPLAIN (ANALYZE,BUFFERS,FORMAT JSON) '+c.sql,c.params).fetchone()[0][0]
  print(json.dumps({'case':i,'explain_seconds':plan['Execution Time']/1000,'nodes':expensive(plan['Plan'])}),flush=True)
 except Exception as exc:print(json.dumps({'case':i,'explain_error':type(exc).__name__}),flush=True)
'''
subprocess.run(KUB+['exec','-i','-n','video-summary',running[0]['metadata']['name'],'-c','publisher','--','python','-'],input=code,text=True,check=True)
