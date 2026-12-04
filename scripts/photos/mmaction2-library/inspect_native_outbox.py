"""Inspect native acceptance authority for retained evidence without changing claims."""
import json
from pathlib import Path
import sys
import subprocess
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'server-migration'))
from start_handoff import remote

READ = r'''import hashlib,json,pathlib,sqlite3,sys
p=json.load(sys.stdin);root=pathlib.Path('/var/lib/household-video/coordinator-v1')
runtime=pathlib.Path(json.loads((root/'relocation/source-closed.json').read_bytes())['runtime'])
out={'runtime':str(runtime)}
with sqlite3.connect((runtime/'queue.sqlite3').as_uri()+'?mode=ro',uri=True) as db:
 db.row_factory=sqlite3.Row;db.execute('PRAGMA query_only=ON');db.execute('BEGIN')
 out['schemas']=[dict(r) for r in db.execute("SELECT name,sql FROM sqlite_master WHERE name LIKE 'temporal_index%' AND type='table'")]
 out['outbox']=[dict(r) for r in db.execute('SELECT * FROM temporal_index_outbox WHERE asset=?',(p['asset'],))]
 out['stages']=[dict(r) for r in db.execute('SELECT * FROM temporal_stages WHERE asset=?',(p['asset'],))]
 out['outbox_counts']=[list(r) for r in db.execute('SELECT state,count(*) FROM temporal_index_outbox GROUP BY state')]
 out['claim']=[dict(r) for r in db.execute('SELECT * FROM temporal_claims WHERE asset=?',(p['asset'],))]
 out['attempts']=[dict(r) for r in db.execute('SELECT * FROM temporal_attempts WHERE attempt IN (SELECT attempt FROM temporal_claims WHERE asset=?)',(p['asset'],))]
 out['execution']=[dict(r) for r in db.execute('SELECT * FROM temporal_execution WHERE asset=?',(p['asset'],))]
out['descriptor_custody']={r['descriptor']:pathlib.Path(r['descriptor']).is_file() for r in out['outbox'] if 'descriptor' in r}
out['execution_custody']={}
for row in out['execution']:
 path=pathlib.Path(row['provenance_reference'])
 out['execution_custody'][str(path)]=hashlib.file_digest(path.open('rb'),'sha256').hexdigest() if path.is_file() else None
if p.get('code'):
 sys.path.insert(0,p['code']);from source_inputs import database
 with database() as db:
  db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
  out['pg_partition']=db.execute('SELECT source_version,payload_digest,samples,occurrences FROM household_video_index.partitions WHERE asset=%s',(p['asset'],)).fetchall()
  out['pg_frames']=db.execute('SELECT count(*) FROM household_video_index.frames WHERE asset=%s',(p['asset'],)).fetchone()[0]
  out['pg_events']=db.execute('SELECT event,source_version,output_sha256,descriptor_sha256,accepted_at,confirmed FROM household_video_index.events WHERE asset=%s',(p['asset'],)).fetchall()
print(json.dumps(out))'''

if __name__ == '__main__':
    asset = sys.argv[1] if len(sys.argv)>1 else '0072c0c4-1669-42aa-b27d-154452db44bb'
    try:
        code=json.loads(Path('/private/tmp/mmaction2-evidence/library-staged.json').read_bytes())['code']
        result = remote('pumped-piglet', READ, {'asset': asset,'code':code})
    except subprocess.CalledProcessError as error:
        raise RuntimeError(error.stderr[-2000:]) from None
    Path('/private/tmp/mmaction2-evidence/native-outbox-'+asset+'.json').write_text(json.dumps(result, indent=2))
    print(json.dumps({k:v for k,v in result.items() if k not in ('schemas','stages','execution')}))
