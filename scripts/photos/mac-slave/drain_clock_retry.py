"""Pause only new optional Mac offers while its unresolved-clock reader is upgraded."""
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'server-migration'))
from start_handoff import remote

READ=r'''import json,os,pathlib,time
root=pathlib.Path('/var/lib/household-video/coordinator-v1/mac-slave');state=json.loads((root/'schedule/scheduler.json').read_bytes());asset='4ba99e0a-35f5-491f-b60d-c1d4f7ac28de'
active=[p for p in state['parents'] if p.get('enrollment') and p['state']=='active']
if len(active)!=1 or active[0]['enrollment']['plan']['asset']!=asset:raise ValueError('clock_retry_scope_changed')
value={'reason':'qualified_worker_clock_upgrade','asset':asset,'observed':time.time(),'model_signals':0}
path=root/'DRAIN'
if path.exists():
 if json.loads(path.read_bytes()).get('reason')!=value['reason']:raise ValueError('other_drain_owner')
else:
 with path.open('x') as stream:json.dump(value,stream,sort_keys=True);stream.flush();os.fsync(stream.fileno())
print(json.dumps(value))'''

if __name__=='__main__':print(json.dumps(remote('pumped-piglet',READ,{})))
