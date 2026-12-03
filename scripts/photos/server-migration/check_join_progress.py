"""Read native join publication controllers and exact retained errors, never rerun work."""
import hashlib
import json
from pathlib import Path
from start_handoff import remote

READ=r'''import hashlib,json,pathlib,subprocess,sys,time
s=pathlib.Path('/var/lib/household-video/coordinator-v1');cfg=json.loads((s/'provider-config.json').read_bytes());root=pathlib.Path(cfg['root'])
state=json.loads((root/'schedule/scheduler.json').read_bytes());out={'observed':time.time(),'parents':[]}
for parent in state['parents']:
 if parent['state']!='active':continue
 asset=parent.get('enrollment',{}).get('parent_claim',{}).get('asset')
 key='join:'+parent['enrollment_id'];folder=root/'operations'/hashlib.sha256(key.encode()).hexdigest()
 row={'asset':asset,'parent':parent['enrollment_id'],'publication':parent.get('publication'),'files':{}}
 for path in [folder/'operation-error.json',folder/'result.json',*list((folder/'fleet-control/children').glob('*/exit.json'))[-3:]]:
  if path.exists() and path.stat().st_size<=1048576:row['files'][str(path.relative_to(folder))]=json.loads(path.read_bytes())
 out['parents'].append(row)
print(json.dumps(out))'''

if __name__=='__main__':
    result=remote('pumped-piglet',READ,{})
    Path('/private/tmp/video-join-progress.json').write_text(json.dumps(result,indent=2));print(json.dumps(result))
