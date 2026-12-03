"""Read metadata locations for the remaining unregistered claim; never release it."""
import json
from pathlib import Path
from start_handoff import remote

READ=r'''import json,pathlib,sqlite3,time
s=pathlib.Path('/var/lib/household-video/coordinator-v1');runtime=pathlib.Path(json.loads((s/'relocation/source-closed.json').read_bytes())['runtime']);asset='26d2cac8-66af-4ccd-8129-7eb615df5a00'
with sqlite3.connect((runtime/'queue.sqlite3').as_uri()+'?mode=ro',uri=True) as db:
 db.row_factory=sqlite3.Row
 claim=dict(db.execute('SELECT * FROM temporal_claims WHERE asset=?',(asset,)).fetchone());attempt=claim['attempt']
 out={'observed':time.time(),'claim':claim,'siblings':[dict(r) for r in db.execute('SELECT * FROM temporal_claims WHERE attempt=?',(attempt,))],'runtime_entries':[p.name for p in runtime.iterdir()],'state_entries':[p.name for p in s.iterdir()],'matches':[]}
 needles=[asset.encode(),attempt.encode()]
 # Metadata only: no frame/model/output walks. Report all matching small records
 # at the runtime root and the explicit source/preparation/controller journals.
 folders=[runtime,runtime/'stage-feeder',runtime/'remote-dispatch',s,s/'relocation']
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
