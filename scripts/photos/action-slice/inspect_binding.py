"""Inspect selected native binding fields for the frozen cohort; no media reads."""
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'server-migration'))
from start_handoff import remote
READ=r'''import json,pathlib,sqlite3
s=pathlib.Path('/var/lib/household-video/coordinator-v1');runtime=pathlib.Path(json.loads((s/'relocation/source-closed.json').read_bytes())['runtime'])
data=json.loads((s/'action-slice/datasets/a69ffc95741bece77522606499436b9b574bb150a03a83dae547f5db7a3c2100.json').read_bytes())
with sqlite3.connect((runtime/'queue.sqlite3').as_uri()+'?mode=ro',uri=True) as db:
 db.row_factory=sqlite3.Row;out={'jobs_schema':[tuple(r) for r in db.execute('PRAGMA table_info(jobs)')],'stages_schema':[tuple(r) for r in db.execute('PRAGMA table_info(temporal_stages)')],'cases':[]}
 for case in data['cases']:
  job=dict(db.execute('SELECT * FROM jobs WHERE asset=?',(case['asset'],)).fetchone());p=json.loads(pathlib.Path(case['source_evidence']['manifest']).read_bytes())['payload']
  out['cases'].append({'case_id':case['case_id'],'job':{k:v for k,v in job.items() if k in ('asset','source_version','evidence_manifest','state')},'payload_keys':list(p),'profile':p.get('profile'),'observation':p['observations'][0],'sample':p.get('samples',[None])[0]})
print(json.dumps(out))'''
if __name__=='__main__':
 out=remote('pumped-piglet',READ,{});Path('/private/tmp/action-slice-binding-contract.json').write_text(json.dumps(out,indent=2));print(json.dumps({'schema':out['stages_schema'],'case':out['cases'][0]}))
