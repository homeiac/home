"""Read custody inbox and face continuation receipts without touching model workers."""
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'server-migration'))
from start_handoff import remote

READ = r'''import collections,json,pathlib,time
base=pathlib.Path('/var/lib/household-video/coordinator-v1/mmaction2-library');out={'observed':time.time()}
custody=base/'custody';out['custody']={name:len(list(custody.glob('*/'+name))) for name in ('ready.json','qualified.json','acceptance-result.json','indexed.json','held.json','retry.json')}
out['custody_errors']=[json.loads(p.read_bytes()) for p in sorted(custody.glob('*/held.json'))[:3]]
out['faces']=[]
for folder in (base/'library/face-runs').iterdir():
 item={'root':str(folder)}
 for name in ('error.json','progress.json'):
  if (folder/name).exists():item[name]=json.loads((folder/name).read_bytes())
 if (folder/'run.log').exists():item['log']=(folder/'run.log').read_text()[-2000:]
 for path in (folder/'faces').glob('*.json'):
  value=json.loads(path.read_bytes());item['registry']={'uploaded':len(value['frames']),'states':dict(collections.Counter(f['state'] for f in value['frames'])),'faces':sum(len(f['faces']) for f in value['frames']),'expected':value.get('expected_frames')}
 out['faces'].append(item)
print(json.dumps(out))'''

if __name__=='__main__':print(json.dumps(remote('pumped-piglet',READ,{})))
