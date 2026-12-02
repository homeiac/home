"""Read pending cache-controller metadata, never source media."""
import json
from pathlib import Path
from start_handoff import remote
CODE=r'''import hashlib,json,pathlib,subprocess,sys,time
packet=json.load(sys.stdin)
s=pathlib.Path('/var/lib/household-video/coordinator-v1');cfg=json.loads((s/'provider-config.json').read_bytes());root=pathlib.Path(cfg['root']);j=json.loads((root/'schedule/scheduler.json').read_bytes());out=[]
for parent in j['parents']:
 if parent['state'] in ('complete','no_claim'):continue
 for backend,cache in parent.get('caches',{}).items():
  if cache.get('ready') or backend in cfg.get('disabled_backends',[]):continue
  base=root/'operations'/hashlib.sha256(('cache:'+parent['enrollment_id']+':'+backend).encode()).hexdigest()
  row={'parent':parent['enrollment_id'],'backend':backend,'cache':cache,'base':str(base),'metadata':{}}
  for name in ('operation.json','operation-error.json','cache-control/state.json','cache-control/progress.json'):
   p=base/name
   if p.exists():
    v=json.loads(p.read_bytes())
    if name=='operation.json':v={'invocations':len(v['invocations']),'latest_invocation':v['invocations'][-1:] ,'run_id':v['operation'].get('run_id')}
    row['metadata'][name]=v
  out.append(row)
updates={}
for key,unit in packet.get('units',{}).items():
 updates[key]={'state':subprocess.check_output(['systemctl','show',unit,'-p','ActiveState','-p','ExecMainStatus','-p','MainPID'],text=True),'log':subprocess.check_output(['journalctl','-u',unit,'-n','8','--no-pager','-o','cat'],text=True)}
print(json.dumps({'observed':time.time(),'copies':out,'updates':updates}))
'''
if __name__=='__main__':
    packet={'units':{}}
    receipt=Path('/private/tmp/video-cache-recovery-start.json')
    if receipt.exists():packet['units']['cache_recovery']=json.loads(receipt.read_bytes())['unit']
    receipt=Path('/private/tmp/video-mac-priority-upgrade.json')
    if receipt.exists():packet['units']['mac_dispatch_update']=json.loads(json.loads(receipt.read_bytes())['stdout'])['unit']
    result=remote('pumped-piglet',CODE,packet);Path('/private/tmp/video-pending-cache-copies.json').write_text(json.dumps(result))
    print(json.dumps({'observed':result['observed'],'updates':result['updates'],'copies':[{'parent':row['parent'],'backend':row['backend'],'error':row['metadata'].get('operation-error.json'),'phase':row['metadata'].get('cache-control/state.json',{}).get('phase')} for row in result['copies']]}))
