"""Start the qualified, scoped Piglet decoder upgrade under server-owned systemd."""
import hashlib
import json
import sys
import argparse
from start_handoff import HERE,INSTALL,remote

files={'geometry_upgrade.py':(HERE/'geometry_upgrade.py').read_text()}
pin=hashlib.sha256(json.dumps(files,sort_keys=True).encode()).hexdigest()
geometry=hashlib.sha256((HERE/'display_geometry.py').read_bytes()).hexdigest()
parser=argparse.ArgumentParser();parser.add_argument('backend',nargs='?',default='pumped-piglet-vm105/cuda');parser.add_argument('asset',nargs='?')
parser.add_argument('--replacement',help='Recover only exact failed claims on a disabled backend using this selected qualified replacement.')
args=parser.parse_args();backend=args.backend;asset=args.asset
installed=remote('pumped-piglet',INSTALL,{'bundle':pin,'files':files})
CODE=r'''import json,pathlib,subprocess,sys
p=json.load(sys.stdin);release=pathlib.Path('/var/lib/household-video/coordinator-v1/geometry-releases')/p['geometry']/p['qualification'].replace('/','-')
q=json.loads((release/'qualified.json').read_bytes())
if q['geometry_sha256']!=p['geometry'] or q['tests_passed']!=6 or q['backend']!=p['qualification']:raise ValueError('qualification_required')
unit='household-video-select-geometry-'+p['pin'][:12]+'-'+p['backend'].split('/')[0]
subprocess.run(['systemd-run','--unit='+unit,'--collect','--property=TimeoutStopSec=infinity','--property=StandardOutput=append:'+str(release/'selection.log'),'--property=StandardError=append:'+str(release/'selection.log'),'/usr/bin/env','PYTHONPATH=/var/tmp/photo-geometry-20261129-v1/bundle/site','/usr/bin/python3',p['script'],str(release)]+([p['asset']] if p.get('asset') else [])+(['--disabled-backend',p['backend']] if p.get('disabled_recovery') else []),check=True)
print(json.dumps({'unit':unit,'release':str(release)}))
'''
print(json.dumps(remote('pumped-piglet',CODE,{'pin':pin,'geometry':geometry,'script':installed['geometry_upgrade.py'],'backend':backend,'asset':asset,'qualification':args.replacement or backend,'disabled_recovery':bool(args.replacement)})))
