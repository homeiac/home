"""Replace only the new coordinator daemon; running worker/API pins stay unchanged."""
import argparse
import base64
import json
from pathlib import Path
import sys
from rollout_io import pin,seal
from rollout_contract import encoded,digest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'server-migration'))
from start_handoff import remote

INSTALL=r'''
import base64,hashlib,json,pathlib,subprocess,sys,time
p=json.load(sys.stdin);c=p['config'];root=pathlib.Path(c['server_root']);prior=pathlib.Path(c['server_script'])
sys.path.insert(0,str(prior.parent));from rollout_store import seal,status
unitpath=pathlib.Path('/etc/systemd/system/household-video-rough.service');old=unitpath.read_text()
if str(prior)+' '+str(root)+' --daemon' not in old:raise ValueError('unexpected_daemon_revision')
release=root/'daemon-revisions'/p['revision'];release.mkdir(parents=True,exist_ok=True)
for name,item in p['files'].items():
 raw=base64.b64decode(item['content']);assert hashlib.sha256(raw).hexdigest()==item['sha256'];compile(raw,name,'exec');seal(release/name,raw)
seal(release/'previous.service',old.encode());before=status(c['profile'])
new=old.replace(str(prior),str(release/'rollout_store.py'))
# This unit owns only intake/join/metrics threads. Worker inference and per-call
# SSH API processes are outside its cgroup and retain their immutable code paths.
subprocess.run(['systemctl','stop','household-video-rough.service'],check=True)
try:
 unitpath.write_text(new);subprocess.run(['systemctl','daemon-reload'],check=True)
 subprocess.run(['systemctl','start','household-video-rough.service'],check=True)
 subprocess.run(['systemctl','is-active','--quiet','household-video-rough.service'],check=True)
except BaseException:
 unitpath.write_text(old);subprocess.run(['systemctl','daemon-reload'],check=True)
 subprocess.run(['systemctl','start','household-video-rough.service'],check=True);raise
out={'observed':time.time(),'revision':p['revision'],'daemon_script':str(release/'rollout_store.py'),'worker_api_script_unchanged':str(prior),'before':before,'after':status(c['profile']),'protected_compute_restarted':False}
seal(release/'deployment.json',json.dumps(out,sort_keys=True).encode());print(json.dumps(out))
'''
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--config',required=True,type=Path);a=p.parse_args();here=Path(__file__).parent
 names=['rollout_store.py','rollout_contract.py','rollout_views.py','rollout_telemetry.py']
 files={n:{'sha256':pin(here/n),'content':base64.b64encode((here/n).read_bytes()).decode()} for n in names}
 revision=digest({n:v['sha256'] for n,v in files.items()})
 out=remote('pumped-piglet',INSTALL,{'config':json.loads(a.config.read_bytes()),'revision':revision,'files':files})
 seal(a.config.parent/('daemon-'+revision+'.json'),encoded(out));print(json.dumps(out,indent=2))
