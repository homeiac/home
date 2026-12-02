"""Compare a held cache's registered runtime with the selected decoder runtime."""
import json
from start_handoff import remote

CODE=r'''import hashlib,json,pathlib
s=pathlib.Path('/var/lib/household-video/coordinator-v1');cfg=json.loads((s/'provider-config.json').read_bytes());root=pathlib.Path(cfg['root']);j=json.loads((root/'schedule/scheduler.json').read_bytes());out=[]
def differences(a,b,prefix=''):
 if isinstance(a,dict) and isinstance(b,dict):
  return [row for key in a.keys()|b.keys() for row in differences(a.get(key),b.get(key),prefix+'.'+key)]
 return [] if a==b else [{'field':prefix,'before':str(a)[:250],'after':str(b)[:250]}]
for parent in j['parents']:
 for backend,c in parent.get('caches',{}).items():
  if not c.get('hold'):continue
  key='cache:'+parent['enrollment_id']+':'+backend;path=root/'operations'/hashlib.sha256(key.encode()).hexdigest()/'operation.json'
  if not path.exists():continue
  old=json.loads(path.read_bytes())['operation']['runtime'];new=json.loads(pathlib.Path(cfg['backends'][backend]['runtime']['path']).read_bytes())
  out.append({'backend':backend,'parent':parent['enrollment_id'],'error':c.get('error'),'differences':differences(old,new)})
print(json.dumps(out))
'''
if __name__=='__main__':print(json.dumps(remote('pumped-piglet',CODE,{})))
