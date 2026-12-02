"""Replace only the Mac assignment loop, keeping all workers and config intact."""
import hashlib
import json
from pathlib import Path
import re
import shlex
import subprocess

REMOTE=r'''import hashlib,json,pathlib,subprocess,sys
p=json.load(sys.stdin);root=pathlib.Path('/var/lib/household-video/coordinator-v1/mac-slave');raw=p['source'].encode();assert hashlib.sha256(raw).hexdigest()==p['sha256']
cfg=root/'config.json';before=cfg.read_bytes();release=root/'releases'/p['sha256'];release.mkdir(parents=True,exist_ok=True);script=release/'server.py'
if script.exists():assert script.read_bytes()==raw
else:script.write_bytes(raw)
env=['/usr/bin/env','PYTHONDONTWRITEBYTECODE=1','PYTHONPATH=/var/tmp/photo-geometry-20261129-v1/bundle/site']
subprocess.run(env+['/usr/bin/python3',str(script),'--root',str(root),'--check'],check=True)
unit='household-video-mac-dispatch.service';path=pathlib.Path('/etc/systemd/system')/unit;old=path.read_text()
if 'KillMode=process' not in old or 'TimeoutStopSec=infinity' not in old:raise ValueError('unsafe_controller_handoff')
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
here=Path(__file__).resolve().parent;repo=here.parents[2]
address=re.search(r'^([0-9.]+)\s+# still-fawn\s*$',(repo/'proxmox/inventory.txt').read_text(),re.M).group(1)
source=(here/'server.py').read_bytes();packet={'source':source.decode(),'sha256':hashlib.sha256(source).hexdigest()}
result=subprocess.run(['ssh','-o','BatchMode=yes','-o','ConnectTimeout=5','-o','HostName='+address,'-o','HostKeyAlias=still-fawn.maas','root@still-fawn.maas',shlex.join(['/usr/bin/python3','-c',REMOTE])],input=json.dumps(packet),text=True,capture_output=True)
receipt={'exit':result.returncode,'stdout':result.stdout,'stderr':result.stderr};Path('/private/tmp/video-mac-priority-upgrade.json').write_text(json.dumps(receipt,indent=2));print(json.dumps(receipt));raise SystemExit(result.returncode)
