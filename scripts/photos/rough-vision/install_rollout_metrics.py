"""Install a separate read-only metrics timer without restarting compute workers."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
from rollout_io import seal
from rollout_contract import encoded
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'server-migration'))
from start_handoff import remote

INSTALL=r'''
import hashlib,json,pathlib,subprocess,sys
p=json.load(sys.stdin);c=p['config'];root=pathlib.Path(c['server_root']);raw=p['source'].encode()
assert hashlib.sha256(raw).hexdigest()==p['sha256']
release=root/'metrics-revisions'/p['sha256'];release.mkdir(parents=True,exist_ok=True)
script=release/'rollout_metrics.py'
if script.exists() and script.read_bytes()!=raw:raise ValueError('immutable_metrics')
script.write_bytes(raw)
output=pathlib.Path('/var/lib/prometheus/node-exporter/household_rough_detail.prom')
if not output.parent.is_dir():raise ValueError('existing_textfile_collector_required')
command=[c['server_python'],str(script),'--root',str(root),'--server-code',str(pathlib.Path(c['server_script']).parent),'--output',str(output)]
subprocess.run(command,check=True,stdout=sys.stderr)
service='[Unit]\nDescription=Read-only rough video pipeline metrics\n[Service]\nType=oneshot\nUMask=0022\nNice=10\nExecStart='+' '.join(command)+'\n'
timer='[Unit]\nDescription=Rough video metrics refresh\n[Timer]\nOnBootSec=30s\nOnUnitInactiveSec=30s\nUnit=household-video-rough-metrics.service\n[Install]\nWantedBy=timers.target\n'
for name,text in [('household-video-rough-metrics.service',service),('household-video-rough-metrics.timer',timer)]:
 path=pathlib.Path('/etc/systemd/system')/name
 if path.exists() and path.read_text()!=text:(release/(name+'.previous')).write_bytes(path.read_bytes())
 path.write_text(text)
subprocess.run(['systemctl','daemon-reload'],check=True);subprocess.run(['systemctl','enable','--now','household-video-rough-metrics.timer'],check=True,stdout=sys.stderr)
print(json.dumps({'sha256':p['sha256'],'root':str(release),'compute_restarted':False,'metrics':output.read_text()}))
'''
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--config',type=Path,required=True);a=p.parse_args();raw=Path(__file__).with_name('rollout_metrics.py').read_bytes()
 result=remote('pumped-piglet',INSTALL,{'config':json.loads(a.config.read_bytes()),'source':raw.decode(),'sha256':hashlib.sha256(raw).hexdigest()})
 seal(a.config.parent/('metrics-'+result['sha256']+'.json'),encoded(result));print(json.dumps(result))
