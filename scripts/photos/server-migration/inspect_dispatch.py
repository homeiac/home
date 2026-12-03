"""Copy only pinned dispatcher source for local review; never change workers."""
import hashlib
import json
from pathlib import Path
from start_handoff import remote

CODE=r'''import hashlib,json,pathlib
s=pathlib.Path('/var/lib/household-video/coordinator-v1');cfg=json.loads((s/'provider-config.json').read_bytes());release=cfg['dispatch_release'];out={}
for name,pin in release['files'].items():
 if name.endswith('.py') and any(word in name for word in ('chunk_schedule','chunk_native_provider','chunk_owner_client','remote_transport','local_transport','chunk_parent_recovery','chunk_source')):
  path=pathlib.Path(release['path'])/name;raw=path.read_bytes()
  if hashlib.sha256(raw).hexdigest()!=pin:raise ValueError('selected_source_pin')
  out[name]={'sha256':pin,'source':raw.decode()}
owner_raw=pathlib.Path(cfg['owner']['path']).read_bytes()
if hashlib.sha256(owner_raw).hexdigest()!=cfg['owner']['sha256']:raise ValueError('owner_descriptor_pin')
owner=json.loads(owner_raw)
for name,pin in owner['files'].items():
 if name.endswith('.py') and any(word in name for word in ('temporal_queue','queue.py','remote_video.py','chunk_owner_context','claim','chunk_parent','scope','staged_source','motion.py','whole_video.py')):
  raw=(pathlib.Path(owner['release'])/name).read_bytes()
  if hashlib.sha256(raw).hexdigest()!=pin:raise ValueError('owner_source_pin')
  out[name]={'sha256':pin,'source':raw.decode()}
for name in ('source_process_identity','source_invocation'):
 item=cfg.get('source_scope',{}).get(name)
 if item:
  raw=pathlib.Path(item['path']).read_bytes()
  if hashlib.sha256(raw).hexdigest()!=item['sha256']:raise ValueError('source_scope_pin')
  out['source-scope/'+name+'.py']={'sha256':item['sha256'],'source':raw.decode()}
print(json.dumps(out))
'''
if __name__=='__main__':
    result=remote('pumped-piglet',CODE,{})
    root=Path('/private/tmp/video-selected-dispatch');root.mkdir(exist_ok=True)
    for name,value in result.items():
        path=root/name
        if not path.resolve().is_relative_to(root):raise ValueError('source_path_scope')
        if hashlib.sha256(value['source'].encode()).hexdigest()!=value['sha256']:raise ValueError('source_pin')
        path.parent.mkdir(parents=True,exist_ok=True);path.write_text(value['source'])
    print(json.dumps({name:value['sha256'] for name,value in result.items()}))
