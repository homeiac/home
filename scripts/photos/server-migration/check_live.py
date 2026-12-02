"""Compact actual Piglet service, queue, index and chunk progress readback."""
import json
from pathlib import Path
import subprocess
from start_handoff import ssh

CODE=r'''import collections,hashlib,json,pathlib,sqlite3,subprocess,time
s=pathlib.Path('/var/lib/household-video/coordinator-v1');cfg=json.loads((s/'provider-config.json').read_bytes());proof=json.loads((s/'relocation/source-closed.json').read_bytes());runtime=pathlib.Path(proof['runtime']);root=pathlib.Path(cfg['root']);out={'observed':time.time(),'units':{}}
for n in ('chunks','source','index','adopter','mac-dispatch'):
 out['units'][n]=dict(x.split('=',1) for x in subprocess.check_output(['systemctl','show','household-video-'+n+'.service','-p','MainPID','-p','ActiveState','-p','NRestarts'],text=True).splitlines())
for label,path in [('controller',s/'status.json'),('index',runtime/'index-owner-progress.json'),('source',runtime/'stage-feeder/progress.json'),('source_control',runtime/'stage-feeder/supervisor/state.json'),('adopter',s/'adopter-status.json'),('mac',s/'mac-slave/progress.json'),('mac_error',s/'mac-slave/error.json')]:
 if path.exists():
  v=json.loads(path.read_bytes());out[label]={k:v[k] for k in ('observed','phase','state','error','reason','pid','source_checkpoints','last_worker_contact','outbox','stopped') if k in v}
  if label=='controller':out[label]['occupied_or_unknown']=v.get('snapshot',{}).get('occupied_or_unknown')
with sqlite3.connect((runtime/'queue.sqlite3').as_uri()+'?mode=ro',uri=True) as db:
 out['jobs']=dict(db.execute('SELECT state,count(*) FROM jobs GROUP BY state'));out['outbox']=dict(db.execute('SELECT state,count(*) FROM temporal_index_outbox GROUP BY state'))
state=json.loads((root/'schedule/scheduler.json').read_bytes());out['piglet']=[];out['new_operation_errors']=[]
for parent in state['parents']:
 if parent['state'] in ('complete','no_claim'):continue
 cache=parent.get('caches',{}).get('pumped-piglet-vm105/cuda')
 children=[{k:c.get(k) for k in ('operation_id','state','accepted','error','compute_reaped')} for c in parent['children'] if c['backend']=='pumped-piglet-vm105/cuda']
 if cache or children:
  row={'parent':parent['enrollment_id'],'state':parent['state'],'error':parent.get('error'),'cache':cache,'children':children}
  base=root/'operations'/hashlib.sha256(('cache:'+parent['enrollment_id']+':pumped-piglet-vm105/cuda').encode()).hexdigest()
  path=base/'cache-control/state.json'
  if path.exists():
   v=json.loads(path.read_bytes());row['copy']={'phase':v.get('phase'),'source_bytes':v['identity']['source_bytes'],'run_id':v['identity']['run_id'],'files':[p.name for p in path.parent.iterdir()]}
  out['piglet'].append(row)
for p in (root/'operations').glob('*/operation-error.json'):
 v=json.loads(p.read_bytes())
 if v.get('observed',0)>proof['observed']:out['new_operation_errors'].append({'operation':p.parent.name,**v})
out['piglet']=out['piglet'][-8:];out['new_operation_errors']=out['new_operation_errors'][-8:]
recovery=s/'relocation/cache-initialization-recovery.json'
if recovery.exists():out['cache_recovery']=json.loads(recovery.read_bytes())
else:out['cache_recovery_log']=subprocess.check_output(['journalctl','-u','household-video-cache-recover-b6ef6dc5e6f8','-n','18','--no-pager'],text=True)
selected=s/'relocation/local-route-selected.json'
if selected.exists():out['local_route']={k:v for k,v in json.loads(selected.read_bytes()).items() if k!='retired'}
else:out['local_route_log']=subprocess.check_output(['journalctl','-u','household-video-local-route-2664b685f8f6','-n','15','--no-pager'],text=True)
print(json.dumps(out))
'''
r=subprocess.run(ssh('pumped-piglet')+['python3 -'],input=CODE,text=True,capture_output=True,timeout=30,check=True)
Path('/private/tmp/video-piglet-live.json').write_text(r.stdout);print(r.stdout)
