"""Read actual request-bound VM105 units and their native chunk progress."""
import json
from pathlib import Path
import subprocess
import sys
from start_handoff import ssh

GUEST=r'''import json,pathlib,subprocess,sys,time
run=sys.argv[1];root=pathlib.Path('/var/tmp/evidence-job-'+run);unit='evidence-job-'+run
raw=subprocess.check_output(['systemctl','show',unit,'-p','MainPID','-p','ActiveState','-p','SubState','-p','ExecMainStartTimestampMonotonic','-p','ExecMainStatus'],text=True)
out={'observed':time.time(),'run_id':run,'unit':dict(x.split('=',1) for x in raw.splitlines())}
p=root/'progress.json'
if p.exists():
 if p.stat().st_size>1048576:raise ValueError('observation_extent')
 out['progress']=json.loads(p.read_bytes())
if out['unit'].get('ActiveState')=='failed':
 out['failure_log']=subprocess.run(['journalctl','-u',unit,'-n','35','--no-pager','-o','cat'],capture_output=True,text=True,check=True).stdout
print(json.dumps(out))
'''
CODE=r'''import hashlib,json,pathlib,sqlite3,sys,time
p=json.load(sys.stdin);s=pathlib.Path('/var/lib/household-video/coordinator-v1');cfg=json.loads((s/'provider-config.json').read_bytes());sys.path.insert(0,cfg['dispatch_release']['path'])
from photo_geometry.remote_transport import Target,Transport
from photo_geometry.local_transport import configure
configure(Transport,Target)
state=json.loads((pathlib.Path(cfg['root'])/'schedule/scheduler.json').read_bytes());out=[]
children=[c for parent in state['parents'] for c in parent['children'] if c['backend']==p['backend'] and c['state'] not in ('released','no_interval')]
spec=cfg['backends'][p['backend']];runtime_spec=json.loads(pathlib.Path(spec['runtime']['path']).read_bytes())
if p.get('selected_profile'):
 children=[c for c in children if c.get('request',{}).get('execution_profile')==runtime_spec['execution_profile']]
active=[c for c in children if not c.get('accepted')]
for c in (active if active else children[-4:]):
 run=c['operation_id'];t=Transport(Target(runtime_spec['target']),pathlib.Path(cfg['inventory']),run_id=run)
 if p.get('canonical_only'):raw='{}'
 else:code,raw=t.execute(['/usr/bin/python3','-c',p['guest'],run],timeout=20)
 row={'chunk_id':c.get('request',{}).get('chunk_id'),'owner_state':c['state'],'accepted':c.get('accepted'),**json.loads(raw)}
 base=pathlib.Path(cfg['root'])/'operations'/hashlib.sha256(('chunk:'+run).encode()).hexdigest()/'returned'
 row['collection']={name:(base/name).stat().st_size for name in ('return.json','payload.tar','inventory.json','return-binding.json') if (base/name).exists()}
 runtime=pathlib.Path(json.loads((s/'relocation/source-closed.json').read_bytes())['runtime'])
 with sqlite3.connect((runtime/'queue.sqlite3').as_uri()+'?mode=ro',uri=True) as db:
  native=db.execute('SELECT request,state,result FROM temporal_chunk_attempts WHERE attempt=?',(c['request']['chunk_claim']['attempt'],)).fetchone()
  if native is not None:
   if hashlib.sha256(native[0].encode()).hexdigest()!=c['request_sha256']:raise ValueError('native_request_binding')
   result=json.loads(native[2]) if native[2] else None
   row['canonical']={'state':native[1],'request_sha256':c['request_sha256'],'return_sha256':result.get('return_sha256') if result else None,'whole_source_credit':0}
 row['queue_observed']=time.time();out.append(row)
print(json.dumps(out))
'''
import shlex
backend=sys.argv[sys.argv.index('--backend')+1] if '--backend' in sys.argv else 'pumped-piglet-vm105/cuda'
r=subprocess.run(ssh('pumped-piglet')+[shlex.join(['/usr/bin/python3','-c',CODE])],input=json.dumps({'guest':GUEST,'canonical_only':'--canonical-only' in sys.argv,'selected_profile':'--selected-profile' in sys.argv,'backend':backend}),text=True,capture_output=True,timeout=100)
if r.returncode:raise RuntimeError(r.stderr)
Path('/private/tmp/video-'+backend.replace('/','-')+'-real-chunks.json').write_text(r.stdout);print(r.stdout)
