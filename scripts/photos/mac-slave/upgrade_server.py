"""Replace only the Mac assignment loop, keeping all workers and config intact."""
import hashlib
import json
from pathlib import Path
import re
import shlex
import subprocess
import sys

REMOTE=r'''import hashlib,json,pathlib,subprocess,sys
p=json.load(sys.stdin);root=pathlib.Path('/var/lib/household-video/coordinator-v1/mac-slave');raw=p['source'].encode();assert hashlib.sha256(raw).hexdigest()==p['sha256']
cfg=root/'config.json';before=cfg.read_bytes();release=root/'releases'/p['sha256'];release.mkdir(parents=True,exist_ok=True);script=release/'server.py'
if script.exists():assert script.read_bytes()==raw
else:script.write_bytes(raw)
env=['/usr/bin/env','PYTHONDONTWRITEBYTECODE=1','PYTHONPATH=/var/tmp/photo-geometry-20261129-v1/bundle/site']
subprocess.run(env+['/usr/bin/python3',str(script),'--root',str(root),'--check'],check=True)
unit='household-video-mac-dispatch.service';path=pathlib.Path('/etc/systemd/system')/unit;old=path.read_text()
if 'KillMode=process' not in old or 'TimeoutStopSec=infinity' not in old:raise ValueError('unsafe_controller_handoff')
if p.get('drain'):(root/'DRAIN').write_text(json.dumps({'reason':'qualified_optional_worker_upgrade','server_sha256':p['sha256']}))
lines=old.splitlines();lines=[('ExecStart=/usr/bin/python3 '+str(script)+' --root '+str(root)) if line.startswith('ExecStart=') else line for line in lines];new='\n'.join(lines)+'\n'
subprocess.run(['systemctl','stop',unit],check=True)
try:
 if cfg.read_bytes()!=before:raise ValueError('config_changed_during_handoff')
 (release/'previous-unit.service').write_text(old)
 temporary=path.with_suffix('.tmp');temporary.write_text(new);temporary.replace(path)
 subprocess.run(['systemctl','daemon-reload'],check=True)
finally:subprocess.run(['systemctl','start',unit],check=True)
print(json.dumps({'server_sha256':p['sha256'],'config_unchanged':cfg.read_bytes()==before,'model_signals':0}))
'''
LAUNCH=r'''import hashlib,json,os,pathlib,shlex,subprocess,sys
p=json.load(sys.stdin);s=pathlib.Path('/var/lib/household-video/coordinator-v1')
if os.uname().nodename!='pumped-piglet' or not (s/'RELOCATED_ACTIVE').exists():raise ValueError('piglet_coordinator_required')
folder=s/'mac-slave/updates'/p['sha256'];folder.mkdir(parents=True,exist_ok=True)
for name,raw in [('installer.py',p['installer']),('packet.json',json.dumps(p['packet'],sort_keys=True))]:
 path=folder/name
 if path.exists() and path.read_text()!=raw:raise ValueError('immutable_update_changed')
 path.write_text(raw)
unit='household-video-mac-upgrade-'+p['sha256'][:12]
if subprocess.run(['systemctl','is-active','--quiet',unit]).returncode==0:raise ValueError('upgrade_already_running')
command=shlex.join(['/usr/bin/python3',str(folder/'installer.py')])+' < '+shlex.quote(str(folder/'packet.json'))
subprocess.run(['systemd-run','--unit='+unit,'--collect','--property=TimeoutStopSec=infinity','--property=StandardOutput=append:'+str(folder/'update.log'),'--property=StandardError=append:'+str(folder/'update.log'),'/bin/sh','-c',command],check=True)
print(json.dumps({'unit':unit,'folder':str(folder),'mac_required':False}))
'''
here=Path(__file__).resolve().parent;repo=here.parents[2]
address=re.search(r'^([0-9.]+)\s+# pumped-piglet\s*$',(repo/'proxmox/inventory.txt').read_text(),re.M).group(1)
source=(here/'server.py').read_bytes();packet={'source':source.decode(),'sha256':hashlib.sha256(source).hexdigest(),'drain':'--drain' in sys.argv}
launch={'installer':REMOTE,'packet':packet,'sha256':hashlib.sha256((REMOTE+json.dumps(packet,sort_keys=True)).encode()).hexdigest()}
result=subprocess.run(['ssh','-o','BatchMode=yes','-o','ConnectTimeout=5','-o','HostName='+address,'-o','HostKeyAlias=pumped-piglet.maas','root@pumped-piglet.maas',shlex.join(['/usr/bin/python3','-c',LAUNCH])],input=json.dumps(launch),text=True,capture_output=True)
receipt={'exit':result.returncode,'stdout':result.stdout,'stderr':result.stderr};Path('/private/tmp/video-mac-priority-upgrade.json').write_text(json.dumps(receipt,indent=2));print(json.dumps(receipt));raise SystemExit(result.returncode)
