"""Read-only live rollout inventory; no queue, worker or resource mutations."""
from collections import Counter
import json
from pathlib import Path
import sys
import time
from rollout_io import seal
from rollout_contract import encoded
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'server-migration'))
from start_handoff import remote

READ = r'''
import collections,hashlib,json,pathlib,re,subprocess,sys,time
base=pathlib.Path('/var/lib/household-video/coordinator-v1')
scopepath=base/'mmaction2-library/qualification/reviews/a7a5b01cdd90fed82f5630c49cb0e43e5bc6e9435a1747dd1d18ff82257b6cf3/cricket-scope.json'
raw=scopepath.read_bytes()
if hashlib.sha256(raw).hexdigest()!='59011ab384c977e2c4ac6fac03e0404c211f1d38a493df72a2a674ab36239c69':raise ValueError('scope_pin')
scope=json.loads(raw)
unit=subprocess.check_output(['systemctl','show','household-mmaction-library','-p','ExecStart'],text=True)
code=re.search(r'/usr/bin/python3 (\S+)/library.py',unit)[1];sys.path.insert(0,code)
from source_inputs import native_snapshot,database
jobs,stages=native_snapshot()
# Return scope shape first if the frozen contract differs; never infer membership.
members=scope.get('assets',scope.get('members',scope.get('rows')))
if members is None:print(json.dumps({'scope_keys':list(scope),'scope':scope}));sys.exit()
ids={x if isinstance(x,str) else x.get('asset',x.get('id')) for x in members}
if len(ids)!=633 or None in ids:raise ValueError('scope_membership')
rows=[]
for j in jobs:
 if j['asset'] not in ids:continue
 r={k:j.get(k) for k in ('asset','source_version','source_content_sha256','state','duration_ms','evidence_manifest')}
 p=pathlib.Path(j.get('evidence_manifest') or '')
 r['custody']='missing_manifest'
 if p.is_file():
  b=p.read_bytes();sha=hashlib.sha256(b).hexdigest()
  matched=[s for s in stages.get((j['asset'],j['source_version']),[]) if s['reference']==str(p) and s['digest']==sha]
  if len(matched)==1:
   env=json.loads(b);v=env['payload'];r.update(custody='stage_bound_manifest',manifest_sha256=sha,payload_digest=env['sha256'],source_sha256=v['source_sha256'],sample_count=len(v['samples']),observation_count=len(v.get('observations',[])))
   r['sample_example']=v['samples'][0] if v['samples'] else None
   r['observation_example']=v.get('observations',[None])[0] if v.get('observations') else None
  else:r['custody']='binding_mismatch'
 rows.append(r)
with database() as db:
 db.execute('SET TRANSACTION READ ONLY')
 tables=db.execute("SELECT table_schema,table_name FROM information_schema.tables WHERE table_schema IN ('public','household_video_action_evaluation','household_video_index') ORDER BY 1,2").fetchall()
 columns=db.execute("SELECT table_name,column_name,data_type FROM information_schema.columns WHERE table_schema='public' AND table_name IN ('household_video_action_results','household_video_current_actions') ORDER BY 1,ordinal_position").fetchall()
 actions=db.execute('SELECT asset,source_version,status,reason,run_path,result_digest FROM household_video_action_sources WHERE asset=ANY(%s)',(list(ids),)).fetchall()
 native=db.execute('SELECT p.asset,p.source_version,p.payload_digest,v.binding_digest FROM household_video_index.partitions p JOIN household_video_index.provenance_data v USING(asset) WHERE p.asset=ANY(%s)',(list(ids),)).fetchall()
 services=subprocess.check_output(['systemctl','list-units','--all','--type=service','--no-legend','--no-pager'],text=True)
 selected=[x.split()[0] for x in services.splitlines() if any(k in x for k in ('household','photo','cricket','luna'))]
 health=[]
 for name in selected:
  text=subprocess.check_output(['systemctl','show',name,'-p','Id','-p','ActiveState','-p','SubState','-p','MainPID','-p','MemoryCurrent','-p','CPUUsageNSec'],text=True)
  health.append(dict(x.split('=',1) for x in text.splitlines() if '=' in x))
print(json.dumps({'observed':time.time(),'scope_sha256':hashlib.sha256(raw).hexdigest(),'scope':scope,'rows':rows,'missing_native':sorted(ids-{r['asset'] for r in rows}),'native_pg':native,'actions':actions,'tables':tables,'action_columns':columns,'service_health':health,'action_code':code}))
'''

def main():
    data=remote('pumped-piglet',READ,{})
    root=Path(__file__).resolve().parents[1]/'daft-results/private/rough-vision/rollout'/str(time.time_ns())
    seal(root/'inventory.json',encoded(data))
    print(json.dumps({'path':str(root/'inventory.json'),'keys':list(data),
       'custody':dict(Counter(r['custody'] for r in data.get('rows',[]))),
       'actions':dict(Counter(r[2] for r in data.get('actions',[]))),
       'services':data.get('service_health'), 'scope_keys':list(data.get('scope',{})),
       'action_columns':data.get('action_columns')},indent=2))

if __name__=='__main__':main()
