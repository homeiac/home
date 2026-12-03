"""Read one canonical video, saved frame hashes, and exposed index visibility."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'server-migration'))
from start_handoff import remote

CODE = r'''import hashlib,json,pathlib,sqlite3,subprocess,sys,time
p=json.load(sys.stdin);asset=p['asset'];state=pathlib.Path('/var/lib/household-video/coordinator-v1')
cfg=json.loads((state/'provider-config.json').read_bytes())
runtime=pathlib.Path(json.loads((state/'relocation/source-closed.json').read_bytes())['runtime'])
out={'observed':time.time(),'asset':asset}
with sqlite3.connect((runtime/'queue.sqlite3').as_uri()+'?mode=ro',uri=True) as db:
 db.row_factory=sqlite3.Row
 row=db.execute('SELECT asset,state,source_version,evidence_manifest FROM jobs WHERE asset=?',(asset,)).fetchone()
 out['job']=dict(row) if row else None
 out['jobs']={r[0]:r[1] for r in db.execute('SELECT state,count(*) FROM jobs GROUP BY state')}
 out['outbox']=[dict(r) for r in db.execute('SELECT event,state,output_sha256 FROM temporal_index_outbox WHERE asset=?',(asset,))]
 out['outbox_counts']={r[0]:r[1] for r in db.execute('SELECT state,count(*) FROM temporal_index_outbox GROUP BY state')}
j=json.loads((pathlib.Path(cfg['root'])/'schedule/scheduler.json').read_bytes())
out['parents']=[v for v in j['parents'] if v.get('enrollment',{}).get('parent_claim',{}).get('asset')==asset]
manifest=out['job'].get('evidence_manifest') if out['job'] else None
if manifest:
 m=pathlib.Path(manifest);raw=m.read_bytes();e=json.loads(raw);samples=e['payload']['samples']
 frames=[]
 for sample in samples:
  frame=m.parent/sample['file'];actual=hashlib.sha256(frame.read_bytes()).hexdigest()
  if actual!=sample['sha256']:raise ValueError('stored_frame_hash_mismatch')
  frames.append({'path':str(frame),'sha256':actual,'bytes':frame.stat().st_size})
 out['evidence']={'manifest':str(m),'sha256':hashlib.sha256(raw).hexdigest(),'frames':frames,'observations':len(e['payload']['observations'])}
directory=(runtime/'projection-current').resolve()
if (directory/'temporal.sqlite3').is_file():
 with sqlite3.connect((directory/'temporal.sqlite3').as_uri()+'?mode=ro',uri=True) as db:
  out['exposed_index']={'directory':str(directory),'partitions':db.execute('SELECT count(*) FROM partitions WHERE asset=?',(asset,)).fetchone()[0],'observations':db.execute('SELECT count(*) FROM observations WHERE asset=?',(asset,)).fetchone()[0]}
out['index_service']=subprocess.check_output(['systemctl','show','household-video-index','-p','ActiveState','-p','MainPID'],text=True)
print(json.dumps(out))'''

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('asset')
    args = parser.parse_args()
    try:
        result = remote('pumped-piglet', CODE, {'asset': args.asset})
    except subprocess.CalledProcessError as exc:
        raise SystemExit(exc.stderr)
    folder = HERE / 'private'
    folder.mkdir(exist_ok=True)
    (folder / 'asset-status.json').write_text(json.dumps(result, indent=2))
    result['parents'] = [{
        'state': v.get('state'),
        'children': [{k: c.get(k) for k in ('state', 'operation_id', 'backend', 'accepted')} for c in v['children']],
    } for v in result['parents']]
    print(json.dumps(result))
