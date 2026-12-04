"""Read or commit a qualified single-source recovery with the installed native writer."""
import argparse
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'server-migration'))
from start_handoff import remote

CONTROL = r'''import hashlib,json,pathlib,subprocess,sys,time
p=json.load(sys.stdin);root=pathlib.Path(p['root']);base=pathlib.Path('/var/lib/household-video/coordinator-v1/mmaction2-library/custody')
if root.parent!=base:raise ValueError('recovery_scope')
if p['commit']:
 qualification=json.loads((root/'qualified.json').read_bytes())
 if hashlib.file_digest(pathlib.Path(qualification['descriptor']).open('rb'),'sha256').hexdigest()!=qualification['descriptor_sha256']:raise ValueError('qualification_changed')
 unit='household-video-custody-commit-'+root.name[:28]+'-'+str(time.time_ns())
 subprocess.run(['systemd-run','--unit='+unit,'--collect','--property=Nice=10','--property=StandardOutput=append:'+str(root/'commit.log'),'--property=StandardError=append:'+str(root/'commit.log'),'/usr/bin/python3',str(root/'recover_legacy.py'),str(root),'--commit'],check=True)
 print(json.dumps({'root':str(root),'unit':unit,'mac_required':False}))
else:
 out={'root':str(root),'observed':time.time()}
 for name in ('qualified.json','acceptance-result.json','qualification.log','commit.log'):
  path=root/name
  if path.exists():out[name]=json.loads(path.read_bytes()) if name.endswith('.json') else path.read_text()[-3500:]
 print(json.dumps(out))'''

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('root');parser.add_argument('--commit',action='store_true');args=parser.parse_args()
    print(json.dumps(remote('pumped-piglet',CONTROL,{'root':args.root,'commit':args.commit})))
