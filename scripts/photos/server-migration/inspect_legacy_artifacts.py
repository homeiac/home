"""Audit retained legacy artifacts and exact pretransport failures without model work."""
import json
from pathlib import Path
from start_handoff import remote

GUEST=r'''import hashlib,json,pathlib,sys
p=json.loads(sys.argv[1]);root=pathlib.Path('/var/tmp/evidence-job-'+p['run_id']);out={'root':str(root),'exists':root.exists(),'boot_id':pathlib.Path('/proc/sys/kernel/random/boot_id').read_text().strip()}
if root.exists():
 out['entries']=[str(path.relative_to(root)) for pattern in ('*','package/job/*') for path in root.glob(pattern)]
 out['metadata']={}
 for path in root.glob('*.json'):
  if path.stat().st_size<=131072:out['metadata'][path.name]=json.loads(path.read_bytes())
 out['logs']={}
 for pattern in ('*.log','*.stderr','*stderr*'):
  for path in root.glob(pattern):
   if path.is_file():
    with path.open('rb') as stream:stream.seek(max(0,path.stat().st_size-3500));out['logs'][path.name]=stream.read().decode(errors='replace')
 out['complete_receipts']=[{'path':str(path),'sha256':hashlib.file_digest(path.open('rb'),'sha256').hexdigest()} for path in (root/'package/job').rglob('complete.json')]
 out['returns']=[str(path) for path in (root/'package/job').rglob('return.json')]
print(json.dumps(out))'''

READ=r'''import hashlib,json,pathlib,sys,time
p=json.load(sys.stdin);s=pathlib.Path('/var/lib/household-video/coordinator-v1');cfg=json.loads((s/'provider-config.json').read_bytes());sys.path.insert(0,cfg['dispatch_release']['path'])
from photo_geometry.remote_transport import Transport,Target
checked=json.loads((s/'relocation/legacy-claim-recovery/result-checked.json').read_bytes());out={'observed':time.time(),'audit_observed':checked['observed'],'rows':[]}
for row in checked['results']:
 base=pathlib.Path(row['base']);identity=json.loads((base/'fleet-control/identity.json').read_bytes());item={'asset':row['asset'],'base':str(base),'audit_state':row['state'],'local_metadata':{},'metadata_files':[]}
 for pattern in ('*.json','fleet-control/*.json','fleet-control/children/*/exit.json','returned/*.json'):
  for path in base.glob(pattern):
   item['metadata_files'].append(str(path.relative_to(base)))
   if path.name!='prepared.json' and path.stat().st_size<=131072:item['local_metadata'][str(path.relative_to(base))]=json.loads(path.read_bytes())
 t=Transport(Target.STILL_FAWN,pathlib.Path(cfg['inventory']),run_id=identity['run_id'])
 try:
  _,raw=t.execute(['/usr/bin/python3','-c',p['guest'],json.dumps({'run_id':identity['run_id']})],timeout=20);item['remote']=json.loads(raw)
 except Exception as error:item['remote_error']=type(error).__name__+':'+str(error)
 out['rows'].append(item)
print(json.dumps(out))'''

if __name__=='__main__':
    value=remote('pumped-piglet',READ,{'guest':GUEST});path=Path('/private/tmp/video-legacy-artifacts-postboot.json');path.write_text(json.dumps(value,indent=2))
    print(json.dumps({'observed':value['observed'],'rows':[{'asset':row['asset'],'audit_state':row['audit_state'],'local_files':row['metadata_files'],'remote_exists':row.get('remote',{}).get('exists'),'complete_receipts':row.get('remote',{}).get('complete_receipts'),'error':row.get('remote_error')} for row in value['rows']],'receipt':str(path)}))
