"""Read existing source, caption and native-face authorities; never enqueue work."""
import json,sys,time
from pathlib import Path
from rollout_io import seal,pin
from rollout_contract import encoded
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'server-migration'))
from start_handoff import remote

READ=r'''
import json,pathlib,sqlite3,sys,time
p=json.load(sys.stdin);sys.path.insert(0,str(pathlib.Path(p['server_script']).parent));import rollout_store as s
database,snapshot=s.native();jobs,stages=snapshot()
with database() as db:
 db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
 faces=db.execute('SELECT asset,count(*),count(*) FILTER(WHERE evidence->>\'person_id\' IS NOT NULL),max(observed) FROM household_video_native_faces GROUP BY asset').fetchall()
 face_map={x[0]:x[1:] for x in faces}
 cricket={x if isinstance(x,str) else x.get('asset',x.get('id')) for x in json.loads(s.SCOPE.read_bytes())['members']}
 captions=[]
 ledger=pathlib.Path('/local-3TB-backup/photo-enrichment/audio-story/ledger.sqlite3')
 with sqlite3.connect(ledger.as_uri()+'?mode=ro',uri=True) as old:
  old.row_factory=sqlite3.Row
  for row in old.execute('SELECT id,path,size_bytes,aliases,visual_summary,visual_source,visual_hash,story,story_state,updated FROM jobs WHERE visual_summary IS NOT NULL'):
   captions.append(dict(row))
 by_size={}
 for row in captions:by_size.setdefault(row['size_bytes'],[]).append(row)
 rows=[]
 for job in jobs:
  try:version=json.loads(job['source_version'])
  except (ValueError,TypeError):continue
  suffix=version[0].removeprefix('/external/gphotos/')
  texts=[t for t in by_size.get(version[2],[]) if any(q==suffix or q.endswith('/'+suffix) for q in [t['path']]+json.loads(t['aliases'] or '[]'))]
  rows.append({'asset':job['asset'],'source_version':job['source_version'],'state':job['state'],'duration_ms':job.get('duration_ms'),'manifest':job.get('evidence_manifest'),'cricket':job['asset'] in cricket,'faces':face_map.get(job['asset'],[0,0,None]),'captions':texts})
print(json.dumps({'observed':time.time(),'rows':rows,'caption_binding':'path/alias plus size, not exact source content; hint until reconciled','native_face_sources':len(faces)}))
'''

if __name__=='__main__':
 config=json.loads(Path(sys.argv[1]).read_bytes());result=remote('pumped-piglet',READ,config)
 root=Path(__file__).resolve().parents[1]/'daft-results/private/rough-vision/general-slice/discovery'/str(time.time_ns())
 seal(root/'inventory.json',encoded(result))
 candidates=[r for r in result['rows'] if not r['cricket'] and r['state'] in ('complete','reused') and r['captions']]
 candidates.sort(key=lambda r:(-bool(r['faces'][1]),-bool(r['faces'][0]),r['duration_ms'] or 10**9))
 print(json.dumps({'root':str(root),'sha256':pin(root/'inventory.json'),'sources':len(result['rows']),'noncricket_with_captions':len(candidates),'candidates':[dict(asset=r['asset'],duration_ms=r['duration_ms'],faces=r['faces'],description=r['captions'][0]['visual_summary']) for r in candidates[:25]]},indent=2))
