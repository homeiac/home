"""Read indexed pose contracts, potential identity/context tables and GPU runtime."""
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'server-migration'))
from start_handoff import remote

READ=r'''import json,os,pathlib,sys,subprocess
sys.path.insert(0,'/var/lib/household-video/coordinator-v1/pg-client/current')
import psycopg
os.environ.setdefault('PGSERVICEFILE','/etc/photo-enrichment/pg_service.conf');os.environ.setdefault('PGPASSFILE','/etc/photo-enrichment/pgpass')
with psycopg.connect(service='photo_pipeline',connect_timeout=10) as db:
 db.execute('SET TRANSACTION READ ONLY');db.execute('SET LOCAL max_parallel_workers_per_gather=0')
 tables=db.execute("SELECT table_schema,table_name FROM information_schema.tables WHERE table_schema NOT IN ('pg_catalog','information_schema') ORDER BY 1,2").fetchall()
 columns=db.execute("SELECT table_schema,table_name,column_name,data_type FROM information_schema.columns WHERE table_schema='household_video_index' OR (table_schema NOT IN ('pg_catalog','information_schema') AND (column_name ILIKE '%face%' OR column_name ILIKE '%person%' OR column_name ILIKE '%track%' OR column_name ILIKE '%scene%')) ORDER BY 1,2,3").fetchall()
 context_columns=db.execute("SELECT table_schema,table_name,column_name,data_type FROM information_schema.columns WHERE table_schema='catalog' OR (table_schema='public' AND table_name IN ('enriched_media','extracted','faces','annotation_history','photo_context')) ORDER BY 1,2,ordinal_position").fetchall()
 rows=db.execute("SELECT asset,track,time,pts,time_base,origin_pts,binding,landmarks FROM household_video_index.observations WHERE landmarks IS NOT NULL AND binding='unique_parent' LIMIT 3").fetchall()
 examples=[]
 for r in rows:
  points=json.loads(r[7]);frame=db.execute('SELECT metadata FROM household_video_index.frames WHERE asset=%s AND sample=(SELECT sample FROM household_video_index.observations WHERE asset=%s AND track=%s AND time=%s LIMIT 1)',(r[0],r[0],r[1],r[2])).fetchone()
  examples.append({'asset':r[0],'track':r[1],'time':r[2],'pts':r[3],'time_base':r[4],'origin_pts':r[5],'binding':r[6],'landmark_count':len(points),'point_columns':len(points[0]),'first_points':points[:3],'frame_metadata':frame})
out={'tables':tables,'columns':columns,'context_columns':context_columns,'examples':examples}
cmd=['/var/lib/household-video/kubectl','--kubeconfig','/var/lib/household-video/kubeconfig','--request-timeout=15s','-n','claudecodeui','exec','deployment/household-video-daft-gpu-worker','-c','ray-worker','--','python','-c',"import importlib.util,json,sys;print(json.dumps({'python':sys.version,'torch':str(importlib.util.find_spec('torch')),'mmcv':str(importlib.util.find_spec('mmcv')),'mmaction':str(importlib.util.find_spec('mmaction'))}))"]
p=subprocess.run(cmd,capture_output=True,text=True,timeout=20);out['gpu_runtime']={'exit':p.returncode,'stdout':p.stdout,'stderr':p.stderr[-1000:]}
print(json.dumps(out))'''

if __name__=='__main__':
    result=remote('pumped-piglet',READ,{})
    Path('/private/tmp/action-slice-input-contract.json').write_text(json.dumps(result,indent=2))
    print(json.dumps({'examples':result['examples'],'gpu_runtime':result['gpu_runtime'],
                      'tables':result['tables'],'contract':'/private/tmp/action-slice-input-contract.json'}))
