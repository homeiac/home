"""Verify retained GPU evidence and native owner imports without changing claims."""
import json
from pathlib import Path
import sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'server-migration'))
from start_handoff import remote

READ=r'''import hashlib,json,os,pathlib,shlex,subprocess,sys
state=pathlib.Path('/var/lib/household-video/coordinator-v1')
cfg=json.loads((state/'provider-config.json').read_bytes())
environment=subprocess.check_output(['systemctl','show','household-video-index.service','--property=Environment','--value'],text=True)
paths=next(v.split('=',1)[1] for v in shlex.split(environment) if v.startswith('PYTHONPATH='))
for path in reversed(paths.split(os.pathsep)):sys.path.insert(0,path)
sys.path.insert(0,cfg['native_release']['path'])
from photo_geometry.chunk_owner_client import Owner
owner=Owner(cfg['owner']);rows=[]
try:
 for path in sorted(pathlib.Path('/var/lib/household-video-daft/keyframe-evidence').glob('*/*/*/provisional.json')):
  value=json.loads(path.read_bytes());verified=0
  for frame in value['frames']:
   target=path.parent/frame['file']
   if target.parent.resolve()!=path.parent.resolve():raise ValueError('frame_scope')
   with target.open('rb') as stream:actual=hashlib.file_digest(stream,'sha256').hexdigest()
   if actual!=frame['sha256']:raise ValueError('frame_digest')
   verified+=1
  rows.append({'asset':value['asset'],'frames':verified,'decoded_frames':value['decoded_frames'],
   'keyframes':sum(f['is_key_frame'] for f in value['frames']),'receipt':str(path),
   'source_current':owner.context['current_version'](value['asset'])==value['source_version'],
   'hardware_decode':value['hardware_decode'],'executor':value['executor']})
finally:owner.close()
print(json.dumps({'retained':rows}))'''

if __name__=='__main__':
 result=remote('pumped-piglet',READ,{})
 (HERE/'private/retained-evidence.json').write_text(json.dumps(result,indent=2))
 print(json.dumps(result))
