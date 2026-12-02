"""Idempotently install only the hash-bound server index service through SSH."""
import hashlib
import json
from pathlib import Path
import subprocess

source = Path('/bundle/indexer.py').read_bytes()
pin = hashlib.sha256(source).hexdigest()
packet = json.dumps({'source': source.decode(), 'sha256': pin})
remote = r'''import hashlib,json,pathlib,subprocess,sys
p=json.load(sys.stdin);data=p['source'].encode();assert hashlib.sha256(data).hexdigest()==p['sha256']
root=pathlib.Path('/var/lib/household-video/coordinator-v1');target=root/'index-releases'/p['sha256']/'indexer.py';target.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
if target.exists():assert target.read_bytes()==data
else:target.write_bytes(data);target.chmod(0o600)
env='/var/tmp/photo-geometry-20261129-v1/bundle/site'
subprocess.run(['/usr/bin/env','PYTHONDONTWRITEBYTECODE=1','PYTHONPATH='+env,'/usr/bin/python3',str(target),'--check'],check=True)
unit='[Unit]\nDescription=Native household video accepted-partition index\nAfter=network-online.target\nWants=network-online.target\nStartLimitIntervalSec=0\n[Service]\nType=simple\nUser=root\nUMask=0077\nRestart=on-failure\nRestartSec=5\nTimeoutStopSec=infinity\nKillMode=process\nEnvironment="PYTHONDONTWRITEBYTECODE=1"\nEnvironment="PYTHONPATH='+env+'"\nExecStart=/usr/bin/python3 '+str(target)+'\n[Install]\nWantedBy=multi-user.target\n'
path=pathlib.Path('/etc/systemd/system/household-video-index.service');changed=not path.exists() or path.read_text()!=unit
if changed:
 if path.exists(): (root/('index-unit-before-'+p['sha256'])).write_bytes(path.read_bytes())
 temp=path.with_suffix('.tmp');temp.write_text(unit);temp.replace(path);subprocess.run(['systemctl','daemon-reload'],check=True)
subprocess.run(['systemctl','enable','household-video-index.service'],check=True)
active=subprocess.run(['systemctl','is-active','--quiet','household-video-index.service']).returncode==0
if changed and active:subprocess.run(['systemctl','restart','household-video-index.service'],check=True)
elif not active:subprocess.run(['systemctl','start','household-video-index.service'],check=True)
print(json.dumps({'installed_sha256':p['sha256'],'unit_changed':changed,'service':'household-video-index.service'}))
'''
# Send code and payload via stdin; credentials stay exclusively in mounted Secret files.
import base64
command = "python3 -c " + __import__('shlex').quote(remote)
subprocess.run(['ssh', '-i', '/work/id_ed25519', '-o', 'BatchMode=yes',
                '-o', 'StrictHostKeyChecking=yes', '-o', 'UserKnownHostsFile=/hostkeys/known_hosts',
                'root@still-fawn.maas', command], input=packet, text=True, check=True)
