"""Read the selected completion/stage schemas and representative receipt shapes."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'server-migration'))
from start_handoff import remote

READ = r'''import json,pathlib,sqlite3
s=pathlib.Path('/var/lib/household-video/coordinator-v1')
runtime=pathlib.Path(json.loads((s/'relocation/source-closed.json').read_bytes())['runtime'])
with sqlite3.connect((runtime/'queue.sqlite3').as_uri()+'?mode=ro',uri=True) as db:
 db.row_factory=sqlite3.Row
 out={'runtime':str(runtime),'schema':dict(db.execute("SELECT name,sql FROM sqlite_master WHERE name IN ('jobs','temporal_stages')")),'counts':dict(db.execute('SELECT state,count(*) FROM jobs GROUP BY state'))}
 out['stages']=[dict(r) for r in db.execute('SELECT stage,count(*) AS n FROM temporal_stages GROUP BY stage')]
 rows=db.execute("SELECT * FROM jobs WHERE state IN ('complete','reused') ORDER BY (SELECT count(*) FROM temporal_stages t WHERE t.asset=jobs.asset AND t.source_version=jobs.source_version),rowid DESC LIMIT 5").fetchall()
 out['examples']=[]
 for row in rows:
  j=dict(row);item={'job':j,'stages':[dict(r) for r in db.execute('SELECT * FROM temporal_stages WHERE asset=? AND source_version=?',(j['asset'],j['source_version']))]}
  p=pathlib.Path(j.get('evidence_manifest') or '')
  if p.is_file():
   d=json.loads(p.read_bytes());item['manifest_envelope_keys']=list(d);v=d.get('payload',d)
   item['manifest']={k:(dict(count=len(x),first=x[:1]) if isinstance(x,list) else x) for k,x in v.items()}
   item['related']={}
   for directory in (p.parent,p.parent.parent/'frames',p.parent.parent/'people'):
    if directory.is_dir():
     for f in sorted(directory.glob('*.json'))[:6]:
      x=json.loads(f.read_bytes());y=x.get('payload',x)
      item['related'][str(f)]={'keys':list(y),'sample_count':len(y.get('samples',[])),'action_count':len(y.get('actions',[])),'profile':y.get('profile'),'policy':y.get('policy'),'first_action':y.get('actions',[])[:1],'evidence_key':y.get('evidence_key')}
  out['examples'].append(item)
print(json.dumps(out))'''

if __name__ == '__main__':
    data = remote('pumped-piglet', READ, {})
    Path('/private/tmp/video-coverage-contract.json').write_text(json.dumps(data, indent=2))
    print(json.dumps({'counts': data['counts'], 'stages': data['stages'],
                      'receipt': '/private/tmp/video-coverage-contract.json'}))
