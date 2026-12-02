"""Read actual optional-worker processes and native server assignments."""
import json
from pathlib import Path
import plistlib
import shlex
import subprocess
import time

base=Path.home()/'Library/Application Support/household-video-slave'
agent=plistlib.loads((Path.home()/'Library/LaunchAgents/com.panderosystems.household-video-slave.plist').read_bytes())
cfg=json.loads(Path(agent['ProgramArguments'][-1]).read_bytes())
out={'observed':time.time(),'configured_slots':cfg['slots'],'mac':{},'processes':[]}
root=Path(cfg['root'])
for name in ('progress','error'):
 p=root/(name+'.json')
 if p.exists():out['mac'][name]=json.loads(p.read_bytes())
for path in (root/'jobs').glob('*/process.json'):
 state=json.loads(path.read_bytes());pid=state.get('pid')
 if type(pid) is not int or pid<=0:continue
 result=subprocess.run(['/bin/ps','-p',str(pid),'-o','pid=,%cpu=,rss=,etime=,command='],capture_output=True,text=True)
 if result.returncode==0 and str(path.parent) in result.stdout:
  progress=path.parent/'progress.json'
  out['processes'].append({'native':result.stdout.strip(),'task':path.parent.name,
    'progress':json.loads(progress.read_bytes()) if progress.exists() else None})
code=r'''import json,pathlib,sqlite3,subprocess,time
s=pathlib.Path('/var/lib/household-video/coordinator-v1');root=s/'mac-slave';cfg=json.loads((s/'provider-config.json').read_bytes());owner=json.loads(pathlib.Path(cfg['owner']['path']).read_bytes());ctx=json.loads(pathlib.Path(owner['config']).read_bytes());runtime=pathlib.Path(ctx['runtime']);o={'observed':time.time(),'units':{}}
for name in ('source','chunks','adopter','index','mac-dispatch'):
 o['units'][name]=subprocess.check_output(['systemctl','show','household-video-'+name+'.service','-p','MainPID','-p','ActiveState'],text=True).strip()
for name in ('progress','error'):
 p=root/(name+'.json')
 if p.exists():o[name]=json.loads(p.read_bytes())
o['operation_failures']=[]
o['policy']=json.loads((root/'config.json').read_bytes())['policy']
import sys
sys.path.insert(0,cfg['native_release']['path'])
from photo_geometry import video_child_controller as children
for folder in sorted((root/'operations').glob('*')):
 for name in ('operation-error.json','result.json'):
  f=folder/name
  if f.exists():
   result={'operation':folder.name,'kind':name,'result':json.loads(f.read_bytes())}
   for intent_path in (folder/'fleet-control/children').glob('*/intent.json'):
    intent=json.loads(intent_path.read_bytes());result['controller']=children.state(intent['installed'],intent['invocation'],intent['request_sha256'])
   o['operation_failures'].append(result)
 if len(o['operation_failures'])>=3:break
with sqlite3.connect((runtime/'queue.sqlite3').as_uri()+'?mode=ro',uri=True) as db:
 o['queue']=dict(db.execute('SELECT state,count(*) FROM jobs GROUP BY state'))
 o['mac_chunks']=dict(db.execute("SELECT state,count(*) FROM temporal_chunk_attempts WHERE json_extract(request,'$.chunk_claim.backend')='mac-slave/cpu' GROUP BY state"))
print(json.dumps(o))
'''
result=subprocess.run(cfg['ssh']+[shlex.join(['/usr/bin/python3','-c',code])],capture_output=True,text=True,check=True,timeout=30)
out['server']=json.loads(result.stdout)
target=Path('/private/tmp/video-mac-slave-status.json');target.write_text(json.dumps(out,indent=2))
print(json.dumps({'observed':out['observed'],'slots':out['configured_slots'],
 'processes':[{'task':p['task'],'native':p['native'].split(' /')[0], 'progress':p['progress']} for p in out['processes']],
 'worker':out['mac'],'claims':out['server']['mac_chunks'],'queue':out['server']['queue'],
 'server_phase':out['server'].get('progress',{}).get('scheduler',{}).get('occupied_or_unknown')}))
