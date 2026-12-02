"""Read actual request-bound VM105 units and their native chunk progress."""
import json
from pathlib import Path
import subprocess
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
CODE=r'''import json,pathlib,sys
p=json.load(sys.stdin);s=pathlib.Path('/var/lib/household-video/coordinator-v1');cfg=json.loads((s/'provider-config.json').read_bytes());sys.path.insert(0,cfg['dispatch_release']['path'])
from photo_geometry.remote_transport import Target,Transport
from photo_geometry.local_transport import configure
configure(Transport,Target)
state=json.loads((pathlib.Path(cfg['root'])/'schedule/scheduler.json').read_bytes());out=[]
children=[c for parent in state['parents'] for c in parent['children'] if c['backend']=='pumped-piglet-vm105/cuda' and c['state']!='released']
for c in children[-4:]:
 run=c['operation_id'];t=Transport(Target.PUMPED_PIGLET,pathlib.Path(cfg['inventory']),run_id=run)
 code,raw=t.execute(['/usr/bin/python3','-c',p['guest'],run],timeout=20)
 out.append({'chunk_id':c.get('request',{}).get('chunk_id'),'owner_state':c['state'],'accepted':c.get('accepted'),**json.loads(raw)})
print(json.dumps(out))
'''
import shlex
r=subprocess.run(ssh('pumped-piglet')+[shlex.join(['/usr/bin/python3','-c',CODE])],input=json.dumps({'guest':GUEST}),text=True,capture_output=True,timeout=100)
if r.returncode:raise RuntimeError(r.stderr)
Path('/private/tmp/video-piglet-real-chunks.json').write_text(r.stdout);print(r.stdout)
