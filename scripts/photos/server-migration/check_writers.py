"""Read the exact old coordinator's local writers, without scanning media."""
import json
from pathlib import Path
import re
import subprocess

repo = Path(__file__).resolve().parents[3]
address = re.search(r'^([0-9.]+)\s+# still-fawn\s*$', (repo/'proxmox/inventory.txt').read_text(), re.M).group(1)
code = r'''import collections,json,pathlib,subprocess,time
s=pathlib.Path('/var/lib/household-video/coordinator-v1');cfg=json.loads((s/'provider-config.json').read_bytes());root=pathlib.Path(cfg['root'])
out={'observed':time.time(),'units':{},'operations':collections.Counter(),'unclosed':[],'errors':collections.Counter()}
out['dispatch_release']=cfg.get('dispatch_release');out['native_release_path']=cfg['native_release']['path']
out['backends']={k:{'offered_increment':v['offered_increment']} for k,v in cfg['backends'].items()}
for name in ('chunks','adopter','mac-dispatch','source','index'):
 out['units'][name]=subprocess.check_output(['systemctl','show','household-video-'+name+'.service','-p','ActiveState','-p','MainPID','-p','KillMode','-p','TimeoutStopUSec','-p','ExecStart'],text=True)
for p in (root/'operations').glob('*/operation.json'):
 v=json.loads(p.read_bytes());inv=v.get('invocations',[])
 if not inv:out['operations']['not_launched']+=1;continue
 i=inv[-1];d=p.parent/'fleet-control/children'/i['id'];exit=d/'exit.json'
 if exit.exists():out['operations']['exited']+=1
 else:out['unclosed'].append({'operation':p.parent.name,'key':v['key'],'child_files':[x.name for x in d.iterdir()] if d.exists() else [],'invocation':i})
 err=p.parent/'operation-error.json'
 if err.exists():
  e=json.loads(err.read_bytes());out['errors'][str(e.get('type'))+':'+str(e.get('reason'))]+=1
out['operations']=dict(out['operations']);out['errors']=dict(out['errors'])
out['processes']=[]
for p in pathlib.Path('/proc').iterdir():
 if not p.name.isdigit():continue
 try:
  argv=(p/'cmdline').read_bytes().replace(b'\0',b' ').decode(errors='replace')
  if (str(s) in argv or str(root) in argv) and 'python3 -' not in argv:out['processes'].append({'pid':int(p.name),'argv':argv[:600]})
 except (FileNotFoundError,PermissionError):pass
print(json.dumps(out))
'''
r=subprocess.run(['ssh','-o','BatchMode=yes','-o','ConnectTimeout=5','-o','HostName='+address,'-o','HostKeyAlias=still-fawn.maas','root@still-fawn.maas','python3 -'],input=code,text=True,capture_output=True,timeout=30,check=True)
Path('/private/tmp/video-relocation-writers.json').write_text(r.stdout)
print(r.stdout)
