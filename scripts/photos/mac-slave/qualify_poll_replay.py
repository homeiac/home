"""Replay the actual mailbox packet with all writes intercepted; no heartbeat update."""
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'server-migration'))
from start_handoff import remote

READ=r'''import collections,json,pathlib,re,subprocess,sys,time
p=json.load(sys.stdin);root=pathlib.Path('/var/lib/household-video/coordinator-v1/mac-slave')
unit=subprocess.check_output(['systemctl','show','household-video-mac-dispatch.service','-p','ExecStart','--value'],text=True)
selected=pathlib.Path(re.search(r'(/var/lib/household-video/coordinator-v1/mac-slave/releases/[a-f0-9]+/server.py)',unit).group(1))
worker=json.loads((root/'worker.json').read_bytes());packet={k:worker[k] for k in ('worker','observed','running','completions','caches')}
out={'observed':time.time(),'completion_receipts':len(packet['completions']),'selected':str(selected),'mutations':0}
for name,code in [('selected',selected.read_text()),('candidate',p['code'])]:
 scope={'__name__':'mailbox_readonly_qualification','__file__':str(selected)};exec(code,scope)
 writes=[]
 def intercept(path,value):
  writes.append({'kind':path.name,'identical':path.exists() and json.loads(path.read_bytes())==value})
 scope['save']=intercept;started=time.perf_counter();result=scope['poll'](root,packet)
 out[name]={'seconds_without_writes':time.perf_counter()-started,'writes':dict(collections.Counter(w['kind'] for w in writes)),
  'identical_receipt_rewrites':sum(w['identical'] for w in writes if w['kind']!='worker.json'),'offered_tasks':len(result['tasks'])}
print(json.dumps(out))'''

if __name__=='__main__':
    result=remote('pumped-piglet',READ,{'code':Path(__file__).with_name('server.py').read_text()})
    Path('/private/tmp/video-mac-poll-qualification.json').write_text(json.dumps(result,indent=2))
    print(json.dumps(result))
