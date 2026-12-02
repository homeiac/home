"""Install the reviewed staging script on Piglet; transfer runs without the Mac."""
import hashlib
import json
from pathlib import Path
import re
import shlex
import subprocess

here=Path(__file__).resolve().parent;repo=here.parents[2];inventory=(repo/'proxmox/inventory.txt').read_text()
address=lambda host:re.search(r'^([0-9.]+)\s+# '+host+r'\s*$',inventory,re.M).group(1)
raw=(here/'pull_state.py').read_bytes();pin=hashlib.sha256(raw).hexdigest()
trusted=subprocess.check_output(['ssh-keygen','-F','still-fawn.maas'],text=True)
keys=['still-fawn.maas '+line.split()[1]+' '+line.split()[2] for line in trusted.splitlines() if line and not line.startswith('#')]
if not keys:raise ValueError('existing_trusted_source_host_key_required')
code=r'''import hashlib,json,pathlib,subprocess,sys
p=json.load(sys.stdin);raw=p['source'].encode();assert hashlib.sha256(raw).hexdigest()==p['sha256'];root=pathlib.Path('/root/household-video-relocation');root.mkdir(mode=0o700,exist_ok=True);script=root/('pull-'+p['sha256']+'.py');(root/'known_hosts').write_text('\n'.join(p['host_keys'])+'\n')
if script.exists():assert script.read_bytes()==raw
else:script.write_bytes(raw)
unit='household-video-relocate-stage'
active=subprocess.run(['systemctl','is-active','--quiet',unit]).returncode==0
if not active:subprocess.run(['systemd-run','--unit='+unit,'--collect','--property=Type=exec','--property=TimeoutStopSec=infinity','/usr/bin/python3',str(script),'--source-address',p['address']],check=True)
print(json.dumps({'unit':unit,'already_running':active,'source_sha256':p['sha256'],'new_queue_writers':0}))
'''
cmd=['ssh','-o','BatchMode=yes','-o','ConnectTimeout=5','-o','HostName='+address('pumped-piglet'),'-o','HostKeyAlias=pumped-piglet.maas','root@pumped-piglet.maas',shlex.join(['/usr/bin/python3','-c',code])]
r=subprocess.run(cmd,input=json.dumps({'source':raw.decode(),'sha256':pin,'address':address('still-fawn'),'host_keys':keys}),text=True,capture_output=True,timeout=30,check=True)
Path('/private/tmp/video-relocation-stage-start.json').write_text(r.stdout);print(r.stdout)
