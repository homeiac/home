"""Launch the existing exact legacy reconciliation under Piglet-owned systemd."""
import argparse
import hashlib
import json
from pathlib import Path
from start_handoff import INSTALL,remote

HERE=Path(__file__).resolve().parent
LAUNCH=r'''import hashlib,json,pathlib,shlex,subprocess,sys,time
p=json.load(sys.stdin);root=pathlib.Path('/var/lib/household-video/coordinator-v1/relocation/legacy-claim-recovery')
root.mkdir(parents=True,exist_ok=True);mode='apply' if p['apply'] else 'check'
prior='household-video-legacy-eb5a09eeb93a-apply'
if subprocess.run(['systemctl','is-active','--quiet',prior]).returncode==0:raise ValueError('prior_recovery_still_active')
folder=root/('run-'+p['pin']+'-'+mode);folder.mkdir(exist_ok=True)
for name in ('result-applied.json','result-checked.json'):
 path=root/name
 if path.exists():
  raw=path.read_bytes();backup=folder/(name+'.before-'+hashlib.sha256(raw).hexdigest())
  if not backup.exists():backup.write_bytes(raw)
environment=subprocess.check_output(['systemctl','show','household-video-index.service','--property=Environment','--value'],text=True)
paths=next(v for v in shlex.split(environment) if v.startswith('PYTHONPATH='))
unit='household-video-legacy-'+p['pin'][:12]+'-'+mode
runner="import os,pathlib,runpy,sys; script,folder,mode=sys.argv[1:];sys.argv=[script]+(['--apply'] if mode=='apply' else []);runpy.run_path(script,run_name='__main__');root=pathlib.Path(folder).parent;raw=(root/('result-applied.json' if mode=='apply' else 'result-checked.json')).read_bytes();target=pathlib.Path(folder)/'result.json';f=target.open('wb');f.write(raw);f.flush();os.fsync(f.fileno());f.close()"
subprocess.run(['systemd-run','--unit='+unit,'--collect','--property=TimeoutStopSec=infinity',
 '--property=StandardOutput=append:'+str(folder/'run.log'),'--property=StandardError=append:'+str(folder/'run.log'),
 '/usr/bin/env','PYTHONDONTWRITEBYTECODE=1',paths,'/usr/bin/python3','-c',runner,p['script'],str(folder),mode],check=True)
print(json.dumps({'unit':unit,'folder':str(folder),'apply':p['apply'],'mac_required':False}))'''

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--apply',action='store_true');args=parser.parse_args()
    files={'recover_legacy_claims.py':(HERE/'recover_legacy_claims.py').read_text()}
    pin=hashlib.sha256(json.dumps(files,sort_keys=True).encode()).hexdigest()
    installed=remote('pumped-piglet',INSTALL,{'bundle':pin,'files':files})
    result=remote('pumped-piglet',LAUNCH,{'pin':pin,'script':installed['recover_legacy_claims.py'],'apply':args.apply})
    Path('/private/tmp/video-legacy-recovery-selected.json').write_text(json.dumps(result,indent=2))
    print(json.dumps(result))
