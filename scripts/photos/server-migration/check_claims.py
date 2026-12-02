"""Read remaining native claim ownership and retained closure references."""
import json
from pathlib import Path
from start_handoff import remote

CODE=r'''import json,pathlib,sqlite3,time
s=pathlib.Path('/var/lib/household-video/coordinator-v1');runtime=pathlib.Path(json.loads((s/'relocation/source-closed.json').read_bytes())['runtime'])
with sqlite3.connect((runtime/'queue.sqlite3').as_uri()+'?mode=ro',uri=True) as db:
 db.row_factory=sqlite3.Row
 out={'observed':time.time(),'columns':{n:[r[1] for r in db.execute('PRAGMA table_info('+n+')')] for n in ('jobs','temporal_claims','temporal_attempts')},'claims':[]}
 for j in db.execute("SELECT * FROM jobs WHERE state='running'"):
  c=db.execute('SELECT * FROM temporal_claims WHERE asset=?',(j['asset'],)).fetchone()
  a=db.execute('SELECT * FROM temporal_attempts WHERE attempt=?',(c['attempt'],)).fetchone() if c else None
  out['claims'].append({'job':dict(j),'claim':dict(c) if c else None,'attempt':dict(a) if a else None})
print(json.dumps(out))
'''
if __name__=='__main__':
    value=remote('pumped-piglet',CODE,{})
    path=Path('/private/tmp/video-remaining-native-claims.json');path.write_text(json.dumps(value))
    print(json.dumps({'count':len(value['claims']),'columns':value['columns'],'examples':value['claims'][:2],'receipt':str(path)}))
