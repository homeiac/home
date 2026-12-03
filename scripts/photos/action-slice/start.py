"""Install source-pinned finite preparation/evaluation on Piglet, not the Mac."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'server-migration'))
from start_handoff import remote

INSTALL=r'''import hashlib,json,pathlib,subprocess,sys,time
p=json.load(sys.stdin);state=pathlib.Path('/var/lib/household-video/coordinator-v1')
if not (state/'RELOCATED_ACTIVE').is_file():raise ValueError('active_coordinator_required')
pin=hashlib.sha256(json.dumps(p['files'],sort_keys=True).encode()).hexdigest();release=state/'action-slice'/'releases'/pin;release.mkdir(parents=True,exist_ok=True)
for name,raw in p['files'].items():
 path=release/name;compile(raw,str(path),'exec')
 if path.exists():
  if path.read_text()!=raw:raise ValueError('immutable_source_changed')
 else:
  with path.open('x') as f:f.write(raw)
run=state/'action-slice'/'runs'/(str(time.time_ns())+'-'+pin[:12]);run.mkdir(parents=True)
packet={'source_sha256':pin,'files':{k:hashlib.sha256(v.encode()).hexdigest() for k,v in p['files'].items()},'dataset':p.get('dataset'),'freeze_only':p['freeze_only'],'qualify_only':p.get('qualify_only',False),'attempt':p.get('attempt','initial')}
(run/'source.json').write_text(json.dumps(packet,sort_keys=True));unit='household-video-action-'+run.name
command=['/usr/bin/python3',str(release/'runner.py'),'--root',str(run)]
if p['freeze_only']:command.append('--freeze-only')
if p.get('qualify_only'):command.append('--qualify-only')
command+=['--attempt',p.get('attempt','initial')]
if p.get('dataset'):command+=['--dataset',p['dataset']]
subprocess.run(['systemd-run','--unit='+unit,'--collect','--property=Nice=10','--property=StandardOutput=append:'+str(run/'run.log'),'--property=StandardError=append:'+str(run/'run.log'),*command],check=True)
print(json.dumps({'unit':unit,'root':str(run),'source_sha256':pin,'mac_required':False,'native_services_changed':0}))'''

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--freeze-only',action='store_true');parser.add_argument('--dataset');parser.add_argument('--qualify-only',action='store_true');parser.add_argument('--attempt',default='initial');args=parser.parse_args()
    files={name:Path(__file__).with_name(name).read_text() for name in ('prepare.py','dataset.py','classifier.py','runner.py','binding.py','qualification.py')}
    files['evidence_coverage.py']=(Path(__file__).resolve().parents[1]/'daft-results/evidence_coverage.py').read_text()
    result=remote('pumped-piglet',INSTALL,{'files':files,'freeze_only':args.freeze_only,'dataset':args.dataset,'qualify_only':args.qualify_only,'attempt':args.attempt})
    Path('/private/tmp/action-slice-run-start.json').write_text(json.dumps(result,indent=2));print(json.dumps(result))
