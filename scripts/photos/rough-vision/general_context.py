"""Reuse saved location and transcript context; never infer or transcribe again."""
import argparse,json,sys,time
from pathlib import Path
from rollout_io import seal,pin
from rollout_contract import encoded
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'server-migration'))
from start_handoff import remote

READ=r"""
import json,pathlib,sqlite3,subprocess,sys,time
p=json.load(sys.stdin);items=p['items'];result=[]
with sqlite3.connect('file:/local-3TB-backup/photo-enrichment/audio-story/ledger.sqlite3?mode=ro',uri=True) as db:
 db.row_factory=sqlite3.Row;db.execute('PRAGMA query_only=ON')
 for item in items:
  saved=[]
  for key in item['caption_ids']:
   row=db.execute('SELECT id,path,size_bytes,aliases,visual_hash,audio_state,audio_hash,transcript,language,story,story_state,updated FROM jobs WHERE id=?',(key,)).fetchone()
   if row:saved.append(dict(row))
  result.append({'asset':item['asset'],'saved_audio':saved})
with sqlite3.connect('file:/local-3TB-backup/photo-enrichment/luna-backfill/immich-context.sqlite3?mode=ro',uri=True) as db:
 for item,value in zip(items,result):
  value['saved_immich']=[]
  for path in item['paths']:
   for row in db.execute('SELECT path,size,metadata FROM context WHERE path=? AND size=?',(path,item['size'])):
    value['saved_immich'].append({'path':row[0],'size_bytes':row[1],'metadata':json.loads(row[2]),'authority':'existing_Immich_metadata_snapshot','snapshot_mtime_ns':pathlib.Path('/local-3TB-backup/photo-enrichment/luna-backfill/immich-context.sqlite3').stat().st_mtime_ns})
with sqlite3.connect('file:/local-3TB-backup/photo-enrichment/luna-backfill/luna-ledger.sqlite3?mode=ro',uri=True) as db:
 db.row_factory=sqlite3.Row;db.execute('PRAGMA query_only=ON')
 tables={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
 for item,value in zip(items,result):
  value['saved_reconciliations']=[];value['saved_luna_captions']=[]
  for path in item['paths']:
   if 'reconciliations' in tables:
    value['saved_reconciliations'].extend(dict(r) for r in db.execute('SELECT id,path,size_bytes,inputs,model,prompt_version,source_generation,state,result,finished FROM reconciliations WHERE path=? AND size_bytes=? AND state=\'ok\' ORDER BY finished DESC LIMIT 2',(path,item['size'])))
   value['saved_luna_captions'].extend(dict(r) for r in db.execute('SELECT id,path,size_bytes,metadata,state,result FROM jobs WHERE path=? AND size_bytes=? AND state=\'ok\'',(path,item['size'])))
code='''import json,sys,duckdb,fcntl
from pathlib import Path
p=json.load(sys.stdin);base=Path('/local-3TB-backup/photo-enrichment/analytics');manifest=json.loads((base/'current.json').read_bytes())
directory=Path(manifest['directory']).resolve();directory.relative_to((base/'generations').resolve())
lease=(directory/'.readers').open('a');fcntl.flock(lease,fcntl.LOCK_SH)
path=Path(manifest['tables']['photo_search']['file']).resolve();path.relative_to(directory)
db=duckdb.connect();db.execute("SET threads=2");db.execute("SET memory_limit='512MB'");db.read_parquet(str(path)).create_view('photo_search')
try:
 out=[]
 for item in p['items']:
  rows=db.execute('SELECT path,size_bytes,location,location_source FROM photo_search WHERE path=ANY(?) AND size_bytes=?',[item['paths'],item['size']]).fetchall()
  out.append({'asset':item['asset'],'locations':[dict(zip(('path','size_bytes','location','location_source'),r)) for r in rows]})
 print(json.dumps({'generation':manifest['generation'],'captured_at':manifest['captured_at'],'rows':out},default=str))
finally:db.close();lease.close()
'''
r=subprocess.run(['/opt/photo-enrichment/context/venv/bin/python','-c',code],input=json.dumps(p),capture_output=True,text=True,timeout=20)
location={'state':'read_error','error_type':'saved_context_read_failed','diagnostic':r.stderr[-1200:]} if r.returncode else json.loads(r.stdout)
print(json.dumps({'observed':time.time(),'audio':result,'location':location,'new_transcription_calls':0}))
"""

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('roots',nargs='+',type=Path);p.add_argument('--user-context',type=Path,help='Private JSON mapping exact asset IDs to explicitly supplied human context');a=p.parse_args();items=[]
 provided=json.loads(a.user_context.read_bytes()) if a.user_context else {}
 if not isinstance(provided,dict):raise ValueError('user_context_asset_map')
 for root in a.roots:
  d=json.loads((root/'input.json').read_bytes());caps=d['previous_ingest']['captions'];paths=sorted({q for c in caps for q in [c['path']]+json.loads(c['aliases'] or '[]')});items.append({'asset':d['spec']['asset'],'caption_ids':[c['id'] for c in caps],'paths':paths,'size':json.loads(d['spec']['source_version'])[2]})
 result=remote('pumped-piglet',READ,{'items':items})
 for root,item in zip(a.roots,items):
  source=next(x for x in result['audio'] if x['asset']==item['asset'])
  value={'asset':item['asset'],'input_sha256':pin(root/'input.json'),'saved_audio':source['saved_audio'],'saved_immich':source['saved_immich'],'saved_reconciliations':source['saved_reconciliations'],'saved_luna_captions':source['saved_luna_captions'],'saved_locations':[x for x in result['location'].get('rows',[]) if x['asset']==item['asset']],'location_snapshot':{k:v for k,v in result['location'].items() if k!='rows'},'observed':result['observed'],'binding':'inherited path/alias+size metadata; not independently exact-content-bound','user_context':None}
  if item['asset'] in provided:
   if not isinstance(provided[item['asset']],dict):raise ValueError('user_context_object')
   value['user_context']={**provided[item['asset']],'numeric_confidence':None,'visual_model_inference':False,'provided_context_file_sha256':pin(a.user_context)}
  seal(root/f'context-{time.time_ns()}.json',encoded(value))
 print(json.dumps({'sources':[{'asset':x['asset'],'audio_states':[r['audio_state'] for r in x['saved_audio']],'immich_places':[v['metadata'].get('place') for v in x['saved_immich']],'reconciliations':len(x['saved_reconciliations']),'luna_captions':len(x['saved_luna_captions'])} for x in result['audio']],'location':result['location']},indent=2))
