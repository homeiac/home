"""Freeze a disjoint rough campaign release; Piglet owns all 633 source tasks."""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import sys
import time
from rollout_io import pin,seal
from rollout_contract import encoded,digest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'server-migration'))
from start_handoff import remote,ssh

INSTALL=r'''
import base64,hashlib,json,os,pathlib,subprocess,sys
p=json.load(sys.stdin);root=pathlib.Path('/var/lib/household-video/coordinator-v1/rough-vision/rollout')/p['profile']
root.mkdir(parents=True,exist_ok=True,mode=0o700);release=root/'code';release.mkdir(exist_ok=True)
for name,sha in p['config']['files'].items():
 if pathlib.Path(name).name!=name:raise ValueError('basename')
 raw=base64.b64decode(p['files'][name]);assert hashlib.sha256(raw).hexdigest()==sha
 compile(raw,name,'exec')
 path=release/name
 if path.exists() and path.read_bytes()!=raw:raise ValueError('immutable_release')
 if not path.exists():
  with path.open('xb') as f:f.write(raw);f.flush();os.fsync(f.fileno())
sys.path.insert(0,str(release));from rollout_store import seal
seal(root/'config.json',json.dumps(p['config'],sort_keys=True,allow_nan=False).encode())
if p['activate']:
 unit='[Unit]\nDescription=Cricket rough enrichment canonical coordinator\nAfter=network-online.target\n[Service]\nType=simple\nUMask=0077\nNice=10\nExecStart=/opt/photo-enrichment/context/venv/bin/python '+str(release/'rollout_store.py')+' '+str(root)+' --daemon\nRestart=on-failure\nRestartSec=10\n[Install]\nWantedBy=multi-user.target\n'
 path=pathlib.Path('/etc/systemd/system/household-video-rough.service')
 if path.exists() and path.read_text()!=unit:raise ValueError('existing_rough_service_requires_fenced_upgrade')
 path.write_text(unit);subprocess.run(['systemctl','daemon-reload'],check=True)
 subprocess.run(['systemctl','enable','--now','household-video-rough.service'],check=True,stdout=sys.stderr)
print(json.dumps({'root':str(root),'script':str(release/'rollout_store.py'),'profile':p['profile'],'activated':p['activate']}))
'''

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--activate',action='store_true');a=parser.parse_args()
    here=Path(__file__).resolve().parent;state=here.parent/'daft-results/private/rough-vision/rollout'
    names=['rollout_contract.py','rollout_store.py','rollout_telemetry.py','rollout_prepare.py','rollout_infer.py','rollout_worker.py','rollout_io.py','rollout_views.py']
    files={n:(here/n).read_bytes() for n in names};files['contracts.py']=(here.parent/'mmaction2-library/contracts.py').read_bytes()
    pins={n:hashlib.sha256(b).hexdigest() for n,b in files.items()}
    profile={'files':pins,'scope_sha256':'59011ab384c977e2c4ac6fac03e0404c211f1d38a493df72a2a674ab36239c69',
        'pipeline':'native retained frames/poses; MPS ROI gaps; upstream BoT-SORT; baseline6s/3s windows; independent perclip Luna-high enrichment; video summaries',
        'sampling':'sparse retained PTS, not dense original frames','pose_cpu_fallback':False,
        'model':'gpt-6-luna','confidence':'uncalibrated candidate self assessment','accepted_actions':False,
        'protected_native_queues':'unchanged','server_owned_state':True,'model_concurrency_initial':2,'prepare_concurrency':1}
    sha=digest(profile);config={**profile,'profile':sha}
    release=state/'releases'/sha;release.mkdir(parents=True,exist_ok=True)
    for name,raw in files.items():seal(release/name,raw)
    result=remote('pumped-piglet',INSTALL,{'profile':sha,'config':config,'activate':a.activate,
        'files':{n:base64.b64encode(b).decode() for n,b in files.items()}})
    worker={'profile':sha,'code_files':pins,'server_root':result['root'],'server_script':result['script'],'ssh_command':ssh('pumped-piglet'),
        'server_python':'/opt/photo-enrichment/context/venv/bin/python',
        'mps_runtime':str((here.parent/'daft-results/private/mac-mps').resolve()),'worker_root':str(state/'workers'/sha)}
    seal(release/'worker-config.json',encoded(worker));seal(release/'installation.json',encoded(result))
    print(json.dumps({**result,'worker_config':str(release/'worker-config.json'),'release':str(release)}))

if __name__=='__main__':main()
