"""Install read-only executive metrics on Piglet; leave all video workers intact."""
import hashlib,json
from pathlib import Path
from start_handoff import remote
CODE=r'''import hashlib,json,os,pathlib,subprocess,sys
p=json.load(sys.stdin);root=pathlib.Path('/var/lib/household-video/coordinator-v1')
if os.uname().nodename!='pumped-piglet' or not (root/'RELOCATED_ACTIVE').exists():raise ValueError('piglet_coordinator_required')
raw=p['source'].encode()
if hashlib.sha256(raw).hexdigest()!=p['sha256']:raise ValueError('source_pin')
release=root/'metrics-releases'/p['sha256'];release.mkdir(parents=True,exist_ok=True);script=release/'executive_metrics.py'
if script.exists() and script.read_bytes()!=raw:raise ValueError('immutable_release_changed')
script.write_bytes(raw);output=pathlib.Path('/var/lib/prometheus/node-exporter/household_video_executive.prom')
if not output.parent.is_dir():raise ValueError('existing_textfile_collector_required')
command=['/usr/bin/python3',str(script),'--root',str(root),'--output',str(output)]
subprocess.run(command,check=True,stdout=sys.stderr)
service='[Unit]\nDescription=Read-only household video executive metrics\n[Service]\nType=oneshot\nExecStart='+ ' '.join(command)+'\nUMask=0022\nNice=10\n'
timer='[Unit]\nDescription=Refresh household video executive metrics\n[Timer]\nOnBootSec=30s\nOnUnitInactiveSec=30s\nUnit=household-video-executive-metrics.service\n[Install]\nWantedBy=timers.target\n'
for name,value in [('household-video-executive-metrics.service',service),('household-video-executive-metrics.timer',timer)]:
 path=pathlib.Path('/etc/systemd/system')/name
 if path.exists() and path.read_text()!=value:(release/(name+'.previous')).write_bytes(path.read_bytes())
 path.write_text(value)
subprocess.run(['systemctl','daemon-reload'],check=True);subprocess.run(['systemctl','enable','--now','household-video-executive-metrics.timer'],check=True)
print(json.dumps({'sha256':p['sha256'],'output':str(output),'mac_required':False,'worker_services_changed':0,'metrics':output.read_text()}))
'''
if __name__=='__main__':
 raw=Path(__file__).with_name('executive_metrics.py').read_bytes();result=remote('pumped-piglet',CODE,{'source':raw.decode(),'sha256':hashlib.sha256(raw).hexdigest()})
 Path('/private/tmp/video-executive-metrics-installed.json').write_text(json.dumps(result));print(json.dumps(result))
