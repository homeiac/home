"""Upgrade only the idle new rough coordinator; preserve its processing profile."""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import sys
from rollout_io import seal,pin
from rollout_contract import encoded,digest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'server-migration'))
from start_handoff import remote
UPGRADE=r'''
import base64,hashlib,json,pathlib,subprocess,sys
p=json.load(sys.stdin);root=pathlib.Path(p['root']);cfg=json.loads((root/'config.json').read_bytes())
old=root/'code';sys.path.insert(0,str(old));from rollout_store import native,seal
database,_=native()
with database() as db:
 exists=db.execute("SELECT to_regclass('household_video_action_evaluation.rough_tasks')").fetchone()[0]
 if exists and db.execute("SELECT count(*) FROM household_video_action_evaluation.rough_tasks WHERE profile=%s AND status IN ('running','reconciliation_required')",(cfg['profile'],)).fetchone()[0]:raise ValueError('rough_worker_has_owned_attempt')
release=root/'server-revisions'/p['revision'];release.mkdir(parents=True,exist_ok=True)
for name,item in p['files'].items():
 raw=base64.b64decode(item['content']);assert hashlib.sha256(raw).hexdigest()==item['sha256'];compile(raw,name,'exec');seal(release/name,raw)
subprocess.run(['/opt/photo-enrichment/context/venv/bin/python','-c','import opentelemetry.sdk.trace,PIL'],check=True)
unitpath=pathlib.Path('/etc/systemd/system/household-video-rough.service');unit=unitpath.read_text()
seal(release/'previous.service',unit.encode())
new=unit.replace(str(old/'rollout_store.py'),str(release/'rollout_store.py'))
if new==unit:raise ValueError('unexpected_prior_service_revision')
subprocess.run(['systemctl','stop','household-video-rough.service'],check=True)
try:
 unitpath.write_text(new);subprocess.run(['systemctl','daemon-reload'],check=True);subprocess.run(['systemctl','start','household-video-rough.service'],check=True)
except BaseException:
 unitpath.write_text(unit);subprocess.run(['systemctl','daemon-reload'],check=True);subprocess.run(['systemctl','start','household-video-rough.service'],check=True);raise
seal(release/'deployment.json',json.dumps({'profile':cfg['profile'],'revision':p['revision'],'files':{n:v['sha256'] for n,v in p['files'].items()},'no_owned_attempts':True},sort_keys=True).encode())
print(json.dumps({'profile':cfg['profile'],'script':str(release/'rollout_store.py'),'revision':p['revision'],'protected_services_changed':0}))
'''
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--config',type=Path,required=True);a=p.parse_args();cfg=json.loads(a.config.read_bytes());here=Path(__file__).parent
    names=['rollout_store.py','rollout_contract.py','rollout_views.py','rollout_telemetry.py']
    files={n:{'sha256':pin(here/n),'content':base64.b64encode((here/n).read_bytes()).decode()} for n in names};revision=digest({n:v['sha256'] for n,v in files.items()})
    out=remote('pumped-piglet',UPGRADE,{'root':cfg['server_root'],'revision':revision,'files':files})
    cfg['server_script']=out['script'];cfg['server_validator_revision']=revision
    target=a.config.with_name('worker-config-server-'+revision[:12]+'.json');seal(target,encoded(cfg));seal(target.with_suffix('.receipt.json'),encoded(out));print(json.dumps({**out,'worker_config':str(target)}))
