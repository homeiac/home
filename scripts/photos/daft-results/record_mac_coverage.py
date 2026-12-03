"""Optional Mac evidence reader; persist native-bound results on Piglet.

This is finite slave work. The coordinator and its coverage refresh continue
without this computer; stored Mac proof always retains its actual check time.
"""
import hashlib
import json
from pathlib import Path
import socket
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'server-migration'))
from start_handoff import remote
from evidence_coverage import inspect

READ = r'''import json,pathlib,sqlite3
root=pathlib.Path('/var/lib/household-video/coordinator-v1');runtime=pathlib.Path(json.loads((root/'relocation/source-closed.json').read_bytes())['runtime'])
with sqlite3.connect((runtime/'queue.sqlite3').as_uri()+'?mode=ro',uri=True) as db:
 db.row_factory=sqlite3.Row;db.execute('PRAGMA query_only=ON');db.execute('BEGIN')
 jobs=[dict(r) for r in db.execute("SELECT asset,source_version,source,state,evidence_manifest FROM jobs WHERE state IN ('complete','reused') ORDER BY asset")]
 stages=[dict(r) for r in db.execute("SELECT asset,source_version,stage,profile,reference,digest,attempt FROM temporal_stages WHERE stage IN ('frames','joints') ORDER BY asset,stage,profile")]
print(json.dumps({'jobs':jobs,'stages':stages}))'''

SAVE = r'''import hashlib,json,pathlib,sys
p=json.load(sys.stdin);raw=json.dumps(p['report'],sort_keys=True).encode();pin=hashlib.sha256(raw).hexdigest()
if pin!=p['sha256']:raise ValueError('mac_coverage_digest')
root=pathlib.Path('/var/lib/household-video/coordinator-v1/evidence-coverage/external');root.mkdir(parents=True,exist_ok=True)
path=root/(pin+'.json')
if path.exists() and path.read_bytes()!=raw:raise ValueError('immutable_external_changed')
with path.open('wb') as f:f.write(raw);f.flush();__import__('os').fsync(f.fileno())
print(json.dumps({'receipt':str(path),'sha256':pin,'videos':len(p['report']['videos'])}))'''

if __name__ == '__main__':
    native = remote('pumped-piglet', READ, {})
    stages = {}
    for row in native['stages']:
        stages.setdefault((row['asset'],row['source_version']),[]).append(row)
    rows = []
    for job in native['jobs']:
        row = inspect(job, stages.get((job['asset'],job['source_version']),[]))
        if any(row[s]['state'] == 'recorded' for s in ('frames','joints','actions')):
            row['custody_host'] = socket.gethostname()
            rows.append(row)
    report = {'version':1,'observed':time.time(),'host':socket.gethostname(),'videos':rows,
              'validator_sha256':hashlib.sha256(Path(__file__).with_name('evidence_coverage.py').read_bytes()).hexdigest(),
              'reader_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
              'model_calls':0,'video_decodes':0,'verification':'native_stage_digest_and_frame_presence'}
    Path('/private/tmp/video-coverage-mac-proof.json').write_text(json.dumps(report,sort_keys=True))
    result = remote('pumped-piglet', SAVE, {'report':report,'sha256':hashlib.sha256(json.dumps(report,sort_keys=True).encode()).hexdigest()})
    print(json.dumps(result))
