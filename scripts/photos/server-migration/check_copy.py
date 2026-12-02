"""Read the current household Piglet cache's native, request-bound byte proof."""
import json
from pathlib import Path
import subprocess
from start_handoff import ssh

CODE=r'''import hashlib,json,pathlib,sys,time
s=pathlib.Path('/var/lib/household-video/coordinator-v1');cfg=json.loads((s/'provider-config.json').read_bytes());sys.path.insert(0,cfg['dispatch_release']['path'])
from photo_geometry.remote_transport import Target,Transport
from photo_geometry.local_transport import configure
from photo_geometry.chunk_owner_client import Owner
from photo_geometry import chunk_cache,chunk_cache_rpc
configure(Transport,Target)
root=pathlib.Path(cfg['root']);state=json.loads((root/'schedule/scheduler.json').read_bytes());out=[]
for parent in state['parents']:
 if parent['state']!='active' or 'pumped-piglet-vm105/cuda' not in parent.get('caches',{}):continue
 base=root/'operations'/hashlib.sha256(('cache:'+parent['enrollment_id']+':pumped-piglet-vm105/cuda').encode()).hexdigest()
 if not (base/'cache-control/state.json').exists():continue
 op=json.loads((base/'operation.json').read_bytes())['operation'];cache=json.loads((base/'cache-control/state.json').read_bytes());owner=Owner(op['owner'])
 try:
  t=Transport(Target(op['runtime']['target']),pathlib.Path(op['inventory']),run_id=op['run_id'])
  def authority(context):
   fresh=owner.source_authority(op['enrollment']);return {'context_sha256':chunk_cache.resident.digest(context),'deadline':fresh['deadline']}
  result=chunk_cache._rpc(lambda a,p:chunk_cache_rpc.artifact(t,op['cache_rpc'],a,p),'inspect',cache['identity'],authority,stage=cache.get('stage'))
  out.append({'observed':time.time(),'parent':parent['enrollment_id'],'target_bytes':cache['identity']['source_bytes'],'phase':cache['phase'],'native':result})
 finally:
  if owner.close().get('all_reaped') is not True:raise ValueError('metadata_cleanup')
print(json.dumps(out))
'''
r=subprocess.run(ssh('pumped-piglet')+['env PYTHONPATH=/var/tmp/photo-geometry-20261129-v1/bundle/site python3 -'],input=CODE,text=True,capture_output=True,timeout=50)
if r.returncode:raise RuntimeError(r.stderr)
Path('/private/tmp/video-piglet-copy-proof.json').write_text(r.stdout);print(r.stdout)
