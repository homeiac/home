"""Read metadata locations for the remaining unregistered claim; never release it."""
import json
from pathlib import Path
from start_handoff import remote

READ=r'''import hashlib,json,pathlib,sqlite3,time
s=pathlib.Path('/var/lib/household-video/coordinator-v1');runtime=pathlib.Path(json.loads((s/'relocation/source-closed.json').read_bytes())['runtime']);asset='26d2cac8-66af-4ccd-8129-7eb615df5a00'
with sqlite3.connect((runtime/'queue.sqlite3').as_uri()+'?mode=ro',uri=True) as db:
 db.row_factory=sqlite3.Row
 claim=dict(db.execute('SELECT * FROM temporal_claims WHERE asset=?',(asset,)).fetchone());attempt=claim['attempt']
 out={'observed':time.time(),'claim':claim,'siblings':[dict(r) for r in db.execute('SELECT * FROM temporal_claims WHERE attempt=?',(attempt,))],'runtime_entries':[p.name for p in runtime.iterdir()],'state_entries':[p.name for p in s.iterdir()],'matches':[]}
 needles=[asset.encode(),attempt.encode()]
 # Metadata only: no frame/model/output walks. Report all matching small records
 # at the runtime root and the explicit source/preparation/controller journals.
 folders=[runtime,runtime/'stage-feeder',runtime/'remote-dispatch',s,s/'relocation',
          runtime/'native-control',runtime/'consumer-service',runtime/'production-0830',
          s/'source-recovery-receipts']
 out['ownership_directories']={str(folder):[p.name for p in folder.iterdir()] for folder in folders if folder.is_dir()}
 out['archived_claims']={}
 out['archived_sha256']={}
 for path in (s/'queue-preflight-archived.sqlite3',s/'relocation/queue.sqlite3'):
  if path.is_file():
   with path.open('rb') as stream:out['archived_sha256'][str(path)]=hashlib.file_digest(stream,'sha256').hexdigest()
   with sqlite3.connect(path.as_uri()+'?mode=ro',uri=True) as archive:
    archive.row_factory=sqlite3.Row
    if archive.execute("SELECT 1 FROM sqlite_master WHERE name='temporal_claims'").fetchone():
     out['archived_claims'][str(path)]=[dict(r) for r in archive.execute('SELECT * FROM temporal_claims WHERE asset=?',(asset,))]
 out['remote_matches']=[]
 for base in (runtime/'remote-dispatch').glob('native-*'):
  for name in ('prepared.json','package/job/request.json','fleet-control/identity.json'):
   path=base/name
   if path.is_file() and path.stat().st_size<1048576:
    raw=path.read_bytes()
    if any(needle in raw for needle in needles):out['remote_matches'].append({'path':str(path),'value':json.loads(raw)})
 out['relocation_proofs']={name:json.loads((s/'relocation'/name).read_bytes()) for name in ('freeze-status.json','source-closed.json','activated.json') if (s/'relocation'/name).is_file()}
 out['migration_keys']=list(json.loads((s/'migration.json').read_bytes()))
 migration=json.loads((s/'migration.json').read_bytes())
 out['migration_scope']={k:v for k,v in migration.items() if k not in ('operations','legacy_returns')}
 canonical=runtime/'evidence'/asset/hashlib.sha256(claim['source_version'].encode()).hexdigest()
 out['canonical_evidence']={'root':str(canonical),'exists':canonical.exists(),'metadata':[]}
 if canonical.is_dir():
  for pattern in ('*.json','chunks/*/*.json','chunks/*/*/*.json'):
   for path in canonical.glob(pattern):
    if path.stat().st_size<=8*1024*1024:out['canonical_evidence']['metadata'].append({'path':str(path),'value':json.loads(path.read_bytes())})
 out['caller_log_matches']={}
 for path in (runtime/'native-control/consumer.stdout',runtime/'native-control/consumer.stderr',runtime/'native-control/source.stdout',runtime/'native-control/source.stderr'):
  if path.is_file():
   matches=[]
   with path.open('r',errors='replace') as stream:
    for index,line in enumerate(stream):
     if asset in line or attempt in line:matches.append({'line':index+1,'text':line.rstrip()})
   out['caller_log_matches'][str(path)]=matches
 for name in ('native-control','evidence'):
  folder=runtime/name
  out['ownership_directories'][str(folder)]=[p.name for p in folder.iterdir()] if folder.is_dir() else []
 # Each caller-owned metadata folder can have an attempt subdirectory. Do not
 # descend into evidence/media or into the model output trees.
 for folder in list(folders):
  if folder.name in ('native-control','consumer-service','production-0830','source-recovery-receipts') and folder.is_dir():
   folders.extend(p for p in folder.iterdir() if p.is_dir() and p.name not in ('evidence','frames','people','joints','models'))
 for folder in folders:
  if not folder.is_dir():continue
  for path in folder.iterdir():
   if not path.is_file() or path.suffix not in ('.json','.jsonl') or path.stat().st_size>8*1024*1024:continue
   raw=path.read_bytes()
   if any(needle in raw for needle in needles):
    try:value=json.loads(raw)
    except ValueError:value={'matching_lines':[line for line in raw.decode().splitlines() if asset in line or attempt in line]}
    out['matches'].append({'path':str(path),'value':value})
print(json.dumps(out))'''

if __name__=='__main__':
    result=remote('pumped-piglet',READ,{})
    path=Path('/private/tmp/video-orphan-source-metadata.json');path.write_text(json.dumps(result,indent=2))
    print(json.dumps({k:v for k,v in result.items() if k!='matches'}|{'matched_paths':[r['path'] for r in result['matches']],'receipt':str(path)}))
