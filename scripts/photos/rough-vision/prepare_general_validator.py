"""Stage pinned Linux wheels in a private overlay; preserve active runtimes."""
import base64,hashlib,json,sys,zipfile
from pathlib import Path
from rollout_io import seal,pin
from rollout_contract import encoded
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'server-migration'))
from start_handoff import remote
SETUP=r'''
import base64,hashlib,json,os,pathlib,sys
p=json.load(sys.stdin)
root=pathlib.Path('/var/lib/household-video/coordinator-v1/rough-vision/general-validator')/p['digest']
target=root/'site';target.mkdir(parents=True,exist_ok=True)
for item in p['files']:
 path=pathlib.PurePosixPath(item['name'])
 if path.is_absolute() or '..' in path.parts:raise ValueError('wheel_path')
 data=base64.b64decode(item['data'],validate=True)
 if hashlib.sha256(data).hexdigest()!=item['sha256']:raise ValueError('wheel_file_hash')
 dest=target/path;dest.parent.mkdir(parents=True,exist_ok=True)
 if dest.exists():
  if dest.read_bytes()!=data:raise ValueError('immutable_validator_file')
 else:
  with dest.open('xb') as f:f.write(data);f.flush();os.fsync(f.fileno())
if p.get('manifest'):
 receipt={'root':str(target),'files':p['manifest']['files'],'wheels':p['manifest']['wheels'],'existing_runtime_modified':False}
 for name,sha in receipt['files'].items():
  if hashlib.sha256((target/name).read_bytes()).hexdigest()!=sha:raise ValueError('overlay_incomplete')
 raw=json.dumps(receipt,sort_keys=True).encode();out=root/'receipt.json'
 if out.exists() and out.read_bytes()!=raw:raise ValueError('overlay_receipt_conflict')
 if not out.exists():
  with out.open('xb') as f:f.write(raw);f.flush();os.fsync(f.fileno())
 for directory in [target,root]:
  fd=os.open(directory,os.O_RDONLY);os.fsync(fd);os.close(fd)
 print(json.dumps({'root':str(target),'receipt_sha256':hashlib.sha256(raw).hexdigest(),'files':len(receipt['files'])}))
else:print(json.dumps({'saved':len(p['files'])}))
'''
if __name__=='__main__':
 root=Path(__file__).resolve().parents[1]/'daft-results/private/rough-vision/general-slice'
 wheels=sorted((root/'validator-wheels').glob('*.whl'));files={}
 if len(wheels)!=7:raise ValueError('seven_pinned_validator_renderer_wheels_required')
 for path in wheels:
  with zipfile.ZipFile(path) as wheel:
   for name in wheel.namelist():
    if not name.endswith('/'):
     if name in files:raise ValueError('wheel_file_collision')
     files[name]=wheel.read(name)
 manifest={'files':{n:hashlib.sha256(v).hexdigest() for n,v in files.items()},'wheels':{p.name:pin(p) for p in wheels}}
 digest=hashlib.sha256(encoded(manifest)).hexdigest();items=[{'name':n,'sha256':manifest['files'][n],'data':base64.b64encode(v).decode()} for n,v in files.items()]
 for start in range(0,len(items),40):remote('pumped-piglet',SETUP,{'digest':digest,'files':items[start:start+40]})
 result=remote('pumped-piglet',SETUP,{'digest':digest,'files':[],'manifest':manifest})
 output=root/f'validator-runtime-{digest}.json'
 seal(output,encoded(result));seal(root/f'validator-manifest-{digest}.json',encoded(manifest));print(json.dumps({'receipt':str(output),**result},indent=2))
