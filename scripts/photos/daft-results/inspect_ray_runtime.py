"""Inspect Ray client/runtime-env failures without inferring work from pod health."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
from check_api import kubectl_command

READ=r'''import json,pathlib,re,socket,subprocess
root=pathlib.Path('/tmp/ray/session_latest/logs');out={}
out['original_mount']=[{'source':v[0],'type':v[2]} for line in pathlib.Path('/proc/mounts').read_text().splitlines()
 if len(v:=line.split())>2 and v[1]=='/external/gphotos']
states=[]
for proc in pathlib.Path('/proc').glob('[0-9]*'):
 try:
  lines=dict(line.split(':',1) for line in (proc/'status').read_text().splitlines() if ':' in line)
  if 'ray' in lines['Name'].lower():states.append({'pid':proc.name,'name':lines['Name'].strip(),'state':lines['State'].strip()})
 except OSError:pass
out['actor_process_states']=states
if '-head-' in socket.gethostname():
 out['pressure']={n:pathlib.Path('/proc/pressure',n).read_text() for n in ('cpu','memory','io')}
for name in ('debug_state.txt','debug_state_gcs.txt'):
 path=root/name
 if path.is_file():
  out[name]='\n'.join(line for line in path.read_text(errors='replace').splitlines()
   if any(word in line.lower() for word in ('cpu','gpu','resource','pending','running','alive','node_id','scheduling','waiting','actor')))[-16000:]
for pattern in ('*client*','runtime_env_agent*','gcs_server.err','raylet.err','raylet.out','worker-*.err','worker-*.out'):
 for path in sorted(root.glob(pattern),key=lambda p:p.stat().st_mtime,reverse=True)[:4]:
  if not path.is_file():continue
  value='\n'.join(path.read_text(errors='replace').splitlines()[-35:])
  value=re.sub(r'postgres(?:ql)?://[^\s\"\x27<>]+','<database connection>',value)
  value=re.sub(r'(?i)(password\s*=\s*)[^\s,;]+',r'\1<redacted>',value)
  out[path.name]=value[-5000:]
print(json.dumps(out))'''

if __name__=='__main__':
    env={**os.environ,'KUBECONFIG':str(Path.home()/'kubeconfig')}
    prefix=kubectl_command()+['--request-timeout=15s','-n','claudecodeui']
    pods=json.loads(subprocess.check_output(prefix+['get','pods','-l','app.kubernetes.io/instance=household-video-daft','-o','json'],env=env,text=True,timeout=20))['items']
    targets=[p for p in pods if p['status']['phase']=='Running' and p['metadata']['labels'].get('app.kubernetes.io/component') in ('head','gpu-worker','worker')]
    def read(pod):
        name=pod['metadata']['name'];container=pod['spec']['containers'][0]['name']
        try:
            p=subprocess.run(prefix+['exec',name,'-c',container,'--','python','-c',READ],env=env,text=True,capture_output=True,timeout=20)
            return name,{'exit':p.returncode,'logs':json.loads(p.stdout) if p.returncode==0 else {},'error':p.stderr}
        except subprocess.TimeoutExpired:return name,{'error':'runtime_read_timeout'}
    with ThreadPoolExecutor(max_workers=3) as pool:result=dict(pool.map(read,targets))
    (Path(__file__).parent/'private/ray-runtime.json').write_text(json.dumps(result,indent=2))
    print(json.dumps(result))
