"""Install the source-pinned coverage projection on Piglet, independently of Mac."""
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'server-migration'))
from start_handoff import remote

INSTALL = r'''import hashlib,json,pathlib,subprocess,sys
p=json.load(sys.stdin);root=pathlib.Path('/var/lib/household-video/coordinator-v1')
if not (root/'RELOCATED_ACTIVE').is_file():raise ValueError('active_coordinator_required')
raw=p['source'].encode();pin=hashlib.sha256((p['source']+p['external']).encode()).hexdigest()
if pin!=p['sha256']:raise ValueError('source_digest')
directory=root/'coverage-releases'/pin;directory.mkdir(parents=True,exist_ok=True)
script=directory/'evidence_coverage.py'
if script.exists() and script.read_bytes()!=raw:raise ValueError('immutable_release_changed')
compile(raw,str(script),'exec');script.write_bytes(raw)
external=directory/'coverage_external.py';data=p['external'].encode();compile(data,str(external),'exec')
if external.exists() and external.read_bytes()!=data:raise ValueError('immutable_external_validator_changed')
external.write_bytes(data)
service='[Unit]\nDescription=Completed video evidence coverage projection\nAfter=network-online.target\n[Service]\nType=oneshot\nExecStart=/usr/bin/python3 '+str(script)+'\nTimeoutStartSec=infinity\nNice=10\nUMask=0022\n'
timer='[Unit]\nDescription=Refresh completed video evidence coverage\n[Timer]\nOnBootSec=45s\nOnUnitInactiveSec=5min\nUnit=household-video-evidence-coverage.service\n[Install]\nWantedBy=timers.target\n'
for name,value in [('household-video-evidence-coverage.service',service),('household-video-evidence-coverage.timer',timer)]:
 path=pathlib.Path('/etc/systemd/system')/name
 if path.exists() and path.read_text()!=value:(directory/(name+'.previous')).write_bytes(path.read_bytes())
 path.write_text(value)
subprocess.run(['systemctl','daemon-reload'],check=True)
subprocess.run(['systemctl','enable','--now','household-video-evidence-coverage.timer'],check=True)
subprocess.run(['systemctl','start','--no-block','household-video-evidence-coverage.service'],check=True)
print(json.dumps({'source_sha256':pin,'script':str(script),'unit':'household-video-evidence-coverage.service','mac_required':False,'native_services_changed':0}))'''

if __name__ == '__main__':
    source = Path(__file__).with_name('evidence_coverage.py').read_bytes()
    external = Path(__file__).with_name('coverage_external.py').read_bytes()
    result = remote('pumped-piglet', INSTALL, {'source': source.decode(), 'external':external.decode(), 'sha256': hashlib.sha256(source+external).hexdigest()})
    Path('/private/tmp/video-coverage-installed.json').write_text(json.dumps(result, indent=2))
    print(json.dumps(result))
