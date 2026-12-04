"""Inspect existing face authorities before publication; no uploads or detection calls."""
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'server-migration'))
from start_handoff import remote

READ = r'''import hashlib,json,pathlib,subprocess,sys,time,uuid
p=json.load(sys.stdin);asset=str(uuid.UUID(p['asset']));out={'asset':asset,'observed':time.time(),'registries':[]}
for directory in ('/var/lib/photo-enrichment/cricket/faces','/var/lib/household-video/coordinator-v1/faces'):
 f=pathlib.Path(directory)/(asset+'.json')
 if f.is_file():out['registries'].append({'path':str(f),'sha256':hashlib.sha256(f.read_bytes()).hexdigest(),'document':json.loads(f.read_bytes())})
k=['/var/lib/household-video/kubectl','--kubeconfig','/var/lib/household-video/kubeconfig','--request-timeout=15s']
sql="SELECT coalesce(json_agg(to_jsonb(t)),'[]') FROM asset_face t WHERE \"assetId\"='"+asset+"'"
r=subprocess.run(k+['-n','immich-pilot','exec','deploy/immich-postgres','--','psql','-XAt','-v','ON_ERROR_STOP=1','-U','immich','-d','immich','-c',sql],capture_output=True,text=True,timeout=25)
out['python_paths']=[str(f) for base in ('/var/lib/household-video-daft','/var/lib/photo-enrichment','/var/lib/household-video/coordinator-v1') for f in pathlib.Path(base).glob('*/bin/python*')]
out['host_modules']={n:bool(__import__('importlib.util',fromlist=['find_spec']).find_spec(n)) for n in ['PIL','jsonschema','daft']}
out['native_asset_face_query']={'exit':r.returncode,'rows':json.loads(r.stdout) if r.returncode==0 else None,'error':r.stderr[-500:] if r.returncode else None,
 'time_binding':'original_asset faces do not establish matching retained sample PTS'}
print(json.dumps(out))'''

if __name__ == '__main__':
    result = remote('pumped-piglet', READ, {'asset': '08b4b842-3989-44bd-8f32-0695bd8b14aa'})
    Path('/private/tmp/mmaction2-evidence/face-authorities.json').write_text(json.dumps(result, indent=2))
    print(json.dumps({'registries': len(result['registries']), 'native': result['native_asset_face_query']}))
