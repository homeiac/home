"""Compare exact native/PG custody references before deciding evidence is unavailable."""
import hashlib
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'server-migration'))
from start_handoff import remote

READ = r'''import json,pathlib,sys
p=json.load(sys.stdin);sys.path.insert(0,p['code']);from source_inputs import native_snapshot,database
jobs,stages=native_snapshot();out=[]
for job in jobs:
 if job['state'] not in ('complete','reused') or pathlib.Path(job['evidence_manifest'] or '').is_file():continue
 item={k:job[k] for k in ('asset','source_version','evidence_manifest')};item['stages']=stages[job['asset'],job['source_version']]
 with database() as db:
  db.execute('SET TRANSACTION READ ONLY');item['pg']=db.execute('SELECT manifest,source_version,payload_digest FROM household_video_index.partitions WHERE asset=%s',(job['asset'],)).fetchone()
 out.append(item)
 if len(out)>=5:break
print(json.dumps(out))'''

if __name__ == '__main__':
    code = json.loads(Path('/private/tmp/mmaction2-evidence/library-staged.json').read_bytes())['code']
    rows = remote('pumped-piglet', READ, {'code': code})
    for row in rows:
        path = Path(row['evidence_manifest'] or '')
        row['mac_manifest_present'] = path.is_file()
        if path.is_file():
            raw = path.read_bytes(); envelope = json.loads(raw)
            row['mac_manifest_sha256'] = hashlib.sha256(raw).hexdigest()
            payload = envelope.get('payload', envelope)
            row['mac_frames_present'] = sum((path.parent/s['file']).is_file() for s in payload.get('samples', []))
            row['samples'] = len(payload.get('samples', []))
    Path('/private/tmp/mmaction2-evidence/custody-examples.json').write_text(json.dumps(rows, indent=2))
    print(json.dumps(rows))
