"""Read only current Piglet relocation progress and selected units."""
import json
from pathlib import Path
import re
import subprocess
repo=Path(__file__).resolve().parents[3];address=re.search(r'^([0-9.]+)\s+# pumped-piglet\s*$',(repo/'proxmox/inventory.txt').read_text(),re.M).group(1)
code=r'''import json,pathlib,subprocess,time
root=pathlib.Path('/root/household-video-relocation');out={'observed':time.time()}
for name in ('stage-status.json','handoff-status.json'):
 p=root/name
 if p.exists():out[name]=json.loads(p.read_bytes())
s=pathlib.Path('/var/lib/household-video/coordinator-v1')
for name in ('RELOCATED_ACTIVE','relocation/activated.json'):
 p=s/name
 if p.exists():out[name]=json.loads(p.read_bytes())
p=s/'relocation/controller-preflight.log'
if p.exists():
 try:out['preflight']={'check':json.loads(p.read_bytes()).get('check')}
 except ValueError:out['preflight_tail']=p.read_text()[-2500:]
out['activation_log']=subprocess.run(['journalctl','-u','household-video-relocate-activate-f3279304190d','-n','22','--no-pager'],capture_output=True,text=True).stdout
for name,args in {'stage_unit':['systemctl','show','household-video-relocate-stage','-p','ActiveState','-p','MainPID','-p','ExecMainStatus'],'handoff_unit':['systemctl','show','household-video-relocate-handoff','-p','ActiveState','-p','MainPID','-p','ExecMainStatus'],'handoff_log':['journalctl','-u','household-video-relocate-handoff','-n','3','--no-pager'],'copy_bytes':['zfs','list','-Hp','-o','name,used','local-2TB-zfs/household-video-control','local-2TB-zfs/household-video-runtime'],'python':['python3','--version']}.items():
 r=subprocess.run(args,capture_output=True,text=True,timeout=10);out[name]=r.stdout
print(json.dumps(out))
'''
r=subprocess.run(['ssh','-o','BatchMode=yes','-o','ConnectTimeout=5','-o','HostName='+address,'-o','HostKeyAlias=pumped-piglet.maas','root@pumped-piglet.maas','python3 -'],input=code,text=True,capture_output=True,timeout=20,check=True);Path('/private/tmp/video-relocation-status.json').write_text(r.stdout);print(r.stdout)
