"""Read runtime errors and resource state without changing shared workloads."""
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'server-migration'))
from start_handoff import remote

READ = r'''import json,pathlib,subprocess,sys,time
p=json.load(sys.stdin);root=pathlib.Path('/var/lib/household-video/coordinator-v1/mmaction2-library/library');out={'observed':time.time()}
k=['/var/lib/household-video/kubectl','--kubeconfig','/var/lib/household-video/kubeconfig','--request-timeout=12s']
pods=json.loads(subprocess.check_output(k+['get','pods','-n','claudecodeui','-o','json']))['items']
out['workers']=[{'name':x['metadata']['name'],'uid':x['metadata']['uid'],'status':x['status'],'node':x['spec'].get('nodeName')} for x in pods if x['metadata']['name'].startswith('household-video-daft-gpu-worker-')]
ready=[x for x in pods if x['metadata']['name'].startswith('household-video-daft-gpu-worker-') and x['status']['phase']=='Running']
if len(ready)==1:
 probe='import pathlib,json,os; roots=list(pathlib.Path("/tmp/household-mmaction2").glob("*-standalone")); print(json.dumps({str(r): {"marker":len(list(r.glob(".archive-*"))),"recent":[(str(f.relative_to(r)),f.stat().st_size,f.stat().st_mtime) for f in (r/"base-site/torch/lib").glob("*.so")]} for r in roots}))'
 out['worker_files']=subprocess.run(k+['-n','claudecodeui','exec',ready[0]['metadata']['name'],'-c','ray-worker','--','python','-c',probe],capture_output=True,text=True,timeout=15).stdout
out['disk']=subprocess.check_output(['df','-h',str(root)],text=True)
out['memory']={k:v.strip() for k,v in (line.split(':',1) for line in pathlib.Path('/proc/meminfo').read_text().splitlines()) if k in ('MemTotal','MemAvailable','SwapTotal','SwapFree')}
out['processes']=subprocess.check_output(['ps','-eo','pid,ppid,etime,comm,wchan'],text=True)
pid=int(subprocess.check_output(['systemctl','show','household-mmaction-library','-p','MainPID','--value']))
out['library_children']=[]
for proc in pathlib.Path('/proc').glob('[0-9]*'):
 try:
  if int((proc/'stat').read_text().split()[3])==pid:
   out['library_children'].append({'pid':proc.name,'argv':(proc/'cmdline').read_bytes().decode().split('\x00'),'io':(proc/'io').read_text()})
 except (OSError,ValueError):pass
out['face_errors']=[]
for folder in (root/'face-runs').glob('*'):
 item={'folder':str(folder)}
 for name in ('error.json','run.log','progress.json','result.json'):
  f=folder/name
  if f.exists():item[name]=json.loads(f.read_bytes()) if name.endswith('.json') else f.read_text()[-4000:]
 reg=folder/'faces'/(folder.name[:36]+'.json')
 if reg.exists():
  data=json.loads(reg.read_bytes());item['registry']={'frames':len(data['frames']),'states':{s:sum(f['state']==s for f in data['frames']) for s in {f['state'] for f in data['frames']}},'observed':reg.stat().st_mtime}
 out['face_errors'].append(item)
print(json.dumps(out))'''

if __name__ == '__main__':
    result = remote('pumped-piglet', READ, {})
    Path('/private/tmp/mmaction2-evidence/runtime-inspection.json').write_text(json.dumps(result, indent=2))
    result['processes'] = '\n'.join(line for line in result['processes'].splitlines() if any(k in line for k in ('python','kubectl','tar','sshd')))
    print(json.dumps(result))
