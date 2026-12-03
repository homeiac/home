"""Idempotently install only the hash-bound server index service through SSH."""
import hashlib
import json
from pathlib import Path
import subprocess

source = Path('/bundle/indexer.py').read_bytes()
selection = Path('/bundle/selection_patch.py').read_bytes()
performance = Path('/bundle/performance_patch.py').read_bytes()
pin = hashlib.sha256(source).hexdigest()
packet = json.dumps({'source': source.decode(), 'sha256': pin, 'selection': selection.decode(), 'selection_sha256': hashlib.sha256(selection).hexdigest(), 'performance':performance.decode(), 'performance_sha256':hashlib.sha256(performance).hexdigest()})
remote = r'''import hashlib,json,pathlib,shutil,subprocess,sys
if not pathlib.Path('/var/lib/household-video/coordinator-v1/RELOCATED_ACTIVE').exists():
 print(json.dumps({'state':'waiting_for_coordinator_handoff','services_changed':False}));sys.exit(0)
if pathlib.Path('/etc/household-video/disk-writers-paused').exists():
 print(json.dumps({'state':'paused','reason':'degraded_host_disk','services_changed':False}));sys.exit(0)
p=json.load(sys.stdin);data=p['source'].encode();assert hashlib.sha256(data).hexdigest()==p['sha256']
root=pathlib.Path('/var/lib/household-video/coordinator-v1');target=root/'index-releases'/p['sha256']/'indexer.py';target.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
if target.exists():assert target.read_bytes()==data
else:target.write_bytes(data);target.chmod(0o600)
patch=p['selection'].encode();assert hashlib.sha256(patch).hexdigest()==p['selection_sha256']
performance=p['performance'].encode();assert hashlib.sha256(performance).hexdigest()==p['performance_sha256']
original=root/'adopter-library';pins=json.loads((original/'files.json').read_bytes());sources={name:original/name for name in pins}
for name,expected in pins.items():
 if hashlib.sha256((original/name).read_bytes()).hexdigest()!=expected:raise ValueError('original_library_changed:'+name)
control=json.loads((root/'provider-config.json').read_bytes());ref=control['owner'];owner_raw=pathlib.Path(ref['path']).read_bytes()
if hashlib.sha256(owner_raw).hexdigest()!=ref['sha256']:raise ValueError('native_owner_descriptor_changed')
descriptor=json.loads(owner_raw);owner_root=pathlib.Path(descriptor['release']);prefix='scripts/knowledge-index/'
for name,expected in descriptor['files'].items():
 if name.startswith(prefix+'cricket/'):
  source=owner_root/name
  if hashlib.sha256(source.read_bytes()).hexdigest()!=expected:raise ValueError('native_owner_module_changed:'+name)
  relative=name[len(prefix):];sources[relative]=source;pins[relative]=expected
manifest=json.dumps(pins,sort_keys=True).encode()
library=root/'index-libraries'/hashlib.sha256(manifest+patch+performance).hexdigest()
scope={};exec(compile(patch,'selection_patch.py','exec'),scope)
optimization={};exec(compile(performance,'performance_patch.py','exec'),optimization)
if not library.exists():
 temp=library.with_name(library.name+'.preparing');temp.mkdir(parents=True)
 for name,source in sources.items():
  destination=temp/name;destination.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(source,destination)
 module=temp/'cricket/acceptance_index.py';module.write_text(optimization['patch'](scope['patch'](module.read_text())))
 pins['cricket/acceptance_index.py']=hashlib.sha256(module.read_bytes()).hexdigest()
 (temp/'files.json').write_text(json.dumps(pins,sort_keys=True));temp.rename(library)
env='/var/tmp/photo-geometry-20261129-v1/bundle/site'
subprocess.run(['/usr/bin/env','PYTHONDONTWRITEBYTECODE=1','PYTHONPATH='+env,'VIDEO_INDEX_LIBRARY='+str(library),'/usr/bin/python3',str(target),'--check'],check=True)
unit='[Unit]\nDescription=Native household video accepted-partition index\nAfter=network-online.target\nWants=network-online.target\nStartLimitIntervalSec=0\n[Service]\nType=simple\nUser=root\nUMask=0077\nRestart=on-failure\nRestartSec=5\nTimeoutStopSec=infinity\nKillMode=process\nEnvironment="PYTHONDONTWRITEBYTECODE=1"\nEnvironment="PYTHONPATH='+env+'"\nExecStart=/usr/bin/python3 '+str(target)+'\n[Install]\nWantedBy=multi-user.target\n'
unit=unit.replace('ExecStart=', 'Environment="VIDEO_INDEX_LIBRARY='+str(library)+'"\nExecStart=')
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
                'root@pumped-piglet.maas', command], input=packet, text=True, check=True)
