"""Read exact old-profile retry candidates after a qualified geometry selection."""
import hashlib
import json
from pathlib import Path
import sys
import argparse
from start_handoff import remote

HERE=Path(__file__).resolve().parent
READ=r'''import json,pathlib,sys
p=json.load(sys.stdin);scope={'__name__':'geometry_recovery_check'};exec(p['code'],scope)
s=pathlib.Path('/var/lib/household-video/coordinator-v1');current=json.loads((s/'provider-config.json').read_bytes())
release=s/'geometry-releases'/p['geometry']/(p.get('replacement') or p['backend']).replace('/','-')
q=json.loads((release/'qualified.json').read_bytes())
if p.get('replacement'):
 scope['validate_replacement'](current,q,release,p['backend']);old=new=current
else:
 saved=json.loads((release/'effective-configs.json').read_bytes())
 old,new=scope['rebase_backend'](current,saved['old'],saved['new'],p['backend'])
profile=json.loads(pathlib.Path(old['backends'][p['backend']]['runtime']['path']).read_bytes())['execution_profile']
state=json.loads((pathlib.Path(current['root'])/'schedule/scheduler.json').read_bytes())
candidates=scope['recovery_candidates'](state,p['backend'],None,profile)
print(json.dumps({'release':str(release),'selected':current==new,'tests_passed':q['tests_passed'],
 'candidates':[{'asset':parent['enrollment']['parent_claim']['asset'],'operation_id':child['operation_id'],
  'request_sha256':child['request_sha256'],'error':child.get('error'),'return_reference':bool(child.get('return_reference'))}
  for parent,child in candidates]}))'''

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('backend',nargs='?',default='chief-horse-host/cpu');parser.add_argument('--replacement')
    args=parser.parse_args();backend=args.backend
    result=remote('pumped-piglet',READ,{'code':(HERE/'geometry_upgrade.py').read_text(),
        'geometry':hashlib.sha256((HERE/'display_geometry.py').read_bytes()).hexdigest(),'backend':backend,'replacement':args.replacement})
    Path('/private/tmp/video-geometry-recovery-'+backend.replace('/','-')+'.json').write_text(json.dumps(result,indent=2))
    print(json.dumps(result))
