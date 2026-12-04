"""Read source-current rough clip/video evidence and confidence from existing PG."""
import argparse
import json
from pathlib import Path
import sys
import time
from rollout_io import seal
from rollout_contract import encoded
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'server-migration'))
from start_handoff import remote

READ=r'''
import json,pathlib,sys,time
p=json.load(sys.stdin);sys.path.insert(0,str(pathlib.Path(p['server_script']).parent));import rollout_store as s
database,_=s.native()
with database() as db:
 db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
 rows=db.execute(f"""SELECT r.asset,t.kind,r.scope,r.digest,r.evidence FROM {s.SCHEMA}.current_rough_campaign_outputs r
 JOIN {s.SCHEMA}.rough_tasks t ON t.id=r.task WHERE r.profile=%s AND t.kind IN ('enrich','video')
 AND (%s::text IS NULL OR r.asset=%s) ORDER BY r.observed DESC LIMIT %s""",(p['profile'],p['asset'],p['asset'],p['limit'])).fetchall()
 result=[]
 for asset,kind,scope,digest,e in rows:
  result.append({'asset':asset,'kind':kind,'scope':scope,'digest':digest,'trace_id':e.get('trace_id'),
   'source_version':e.get('source_version'),'actors':e.get('actors',[]),'coverage':e.get('coverage'),
   'scene':e.get('scene'),'coverage_caveat':e.get('coverage_caveat'),'conflicts':e.get('conflicts'),
   'confidence_basis':'explicit model self-assessment, uncalibrated; use usable_confidence only','accepted_actions':0})
 print(json.dumps({'source_current':True,'observed':time.time(),'results':result}))
'''
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--config',type=Path,required=True);p.add_argument('--asset');p.add_argument('--limit',type=int,default=10);a=p.parse_args()
 if not 1<=a.limit<=100:raise ValueError('limit')
 c=json.loads(a.config.read_bytes());data=remote('pumped-piglet',READ,{**c,'asset':a.asset,'limit':a.limit})
 root=Path(__file__).resolve().parents[1]/'daft-results/private/rough-vision/rollout/queries'/str(time.time_ns());seal(root/'result.json',encoded(data))
 print(json.dumps({'path':str(root/'result.json'),'observed':data['observed'],'source_current':True,
  'results':[{'asset':r['asset'],'kind':r['kind'],'scope':r['scope'],'digest':r['digest'],'actors':len(r['actors']),'trace_id':r['trace_id']} for r in data['results']]},indent=2))
