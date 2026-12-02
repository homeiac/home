"""Read configured backends and current native dispatch without historical scans."""
import json
from pathlib import Path
import re
import subprocess

CODE=r'''import json,pathlib,subprocess,time
s=pathlib.Path('/var/lib/household-video/coordinator-v1');cfg=json.loads((s/'provider-config.json').read_bytes());status=json.loads((s/'status.json').read_bytes());o={'observed':time.time(),'backends':{b:{'slots':v['offered_increment']} for b,v in cfg['backends'].items()},'selected_dispatch':cfg.get('dispatch_release',cfg['native_release'])['path'],'status':{k:status.get(k) for k in ('observed','phase','error','pid')},'units':{}}
for n in ('chunks','index'):o['units'][n]=subprocess.check_output(['systemctl','show','household-video-'+n+'.service','-p','MainPID','-p','ExecStart','-p','ActiveState'],text=True)
snap=status.get('snapshot',{});o['occupied']=snap.get('occupied_or_unknown');o['new_backend_parents']=[]
j=json.loads((pathlib.Path(cfg['root'])/'schedule/scheduler.json').read_bytes())
for p in j['parents']:
 if p['state'] not in ('active','enrolling'):continue
 cache=p.get('caches',{}).get('pumped-piglet-vm105/cuda')
 kids=[{k:c.get(k) for k in ('operation_id','state','error','compute_reaped','accepted')} for c in p['children'] if c['backend']=='pumped-piglet-vm105/cuda']
 if cache or kids:o['new_backend_parents'].append({'id':p['enrollment_id'],'cache':cache,'children':kids})
print(json.dumps(o))
'''
repo=Path(__file__).resolve().parents[3]
address=re.search(r'^([0-9.]+)\s+# still-fawn\s*$',(repo/'proxmox/inventory.txt').read_text(),re.M).group(1)
r=subprocess.run(['ssh','-o','BatchMode=yes','-o','ConnectTimeout=5','-o','HostName='+address,'-o','HostKeyAlias=still-fawn.maas','root@still-fawn.maas','python3 -'],input=CODE,text=True,capture_output=True,check=True,timeout=30)
value=json.loads(r.stdout);Path('/private/tmp/video-server-dispatch-status.json').write_text(json.dumps(value,indent=2));print(json.dumps(value))
