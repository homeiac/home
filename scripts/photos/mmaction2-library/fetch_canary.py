"""Retain exact server canary result, input metadata and code for local review."""
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'server-migration'))
from start_handoff import remote

READ = r'''import json,pathlib,sys
p=json.load(sys.stdin);root=pathlib.Path(p['root'])
if not root.is_relative_to('/var/lib/household-video/coordinator-v1/mmaction2-library/runs'):raise ValueError('scope')
receipt=json.loads((root/'input-receipt.json').read_bytes())
out={'files':{n:(root/n).read_text() for n in ('result.json','model-result.json','execution.json','gpu.jsonl')},
 'input':(pathlib.Path(receipt['directory'])/'input.json').read_text(),
 'code':{f.name:f.read_text() for f in (root/'code').glob('*.py')}}
sys.path.insert(0,str(root/'code'));from source_inputs import database
with database() as db:
 db.execute('SET TRANSACTION READ ONLY')
 out['pg_permissions']=db.execute("SELECT current_user,has_schema_privilege(current_user,'public','CREATE'),has_schema_privilege(current_user,'household_video_daft','CREATE')").fetchone()
print(json.dumps(out))'''

if __name__ == '__main__':
    result = remote('pumped-piglet', READ, json.loads(Path('/private/tmp/mmaction2-evidence/canary-start.json').read_bytes()))
    root = Path('/private/tmp/mmaction2-evidence/canary')
    (root/'code').mkdir(parents=True, exist_ok=True)
    for name, content in result['files'].items():
        (root/name).write_text(content)
    (root/'input.json').write_text(result['input'])
    for name, content in result['code'].items():
        (root/'code'/name).write_text(content)
    print(json.dumps({'saved': str(root), 'pg_permissions': result['pg_permissions']}))
