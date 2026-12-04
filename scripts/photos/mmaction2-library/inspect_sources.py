"""Read native library identities, retained custody and PG contracts without claims."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'server-migration'))
from start_handoff import remote

READ = r'''import json,os,pathlib,sqlite3,sys,time
root=pathlib.Path('/var/lib/household-video/coordinator-v1')
runtime=pathlib.Path(json.loads((root/'relocation/source-closed.json').read_bytes())['runtime'])
with sqlite3.connect((runtime/'queue.sqlite3').as_uri()+'?mode=ro',uri=True) as db:
 db.row_factory=sqlite3.Row;db.execute('PRAGMA query_only=ON');db.execute('BEGIN')
 out={'observed':time.time(),'counts':dict(db.execute('SELECT state,count(*) FROM jobs GROUP BY state')),
      'job_schema':db.execute("SELECT sql FROM sqlite_master WHERE name='jobs'").fetchone()[0],
      'examples':[],'runtime':str(runtime)}
 for row in db.execute("SELECT asset,source_version,source,state,evidence_manifest FROM jobs ORDER BY asset"):
  job=dict(row);p=pathlib.Path(job.get('evidence_manifest') or '')
  if not p.is_file():continue
  d=json.loads(p.read_bytes());v=d.get('payload',d);samples=v.get('samples',[])
  if not samples:continue
  item={**job,'manifest':{k:x for k,x in v.items() if k not in ('samples','observations')},
        'samples':len(samples),'first_samples':samples[:2],
        'observation_count':len(v.get('observations',[])),
        'first_observation':v.get('observations',[])[:1],
        'pose_states':dict(__import__('collections').Counter(o.get('pose_state') for o in v.get('observations',[]))),
        'first_supported':next((o for o in v.get('observations',[]) if o.get('landmarks')),None),
        'original_present':pathlib.Path(job['source']).is_file(),
        'frames_present':all((p.parent/s['file']).is_file() for s in samples)}
  out['examples'].append(item)
  if len(out['examples'])==5:break
sys.path.insert(0,str(root/'pg-client/current'));import psycopg
os.environ['PGSERVICEFILE']='/etc/photo-enrichment/pg_service.conf';os.environ['PGPASSFILE']='/etc/photo-enrichment/pgpass'
with psycopg.connect(service='photo_pipeline',connect_timeout=10) as db:
 db.execute('SET TRANSACTION READ ONLY')
 out['pg_columns']=db.execute("SELECT table_schema,table_name,column_name,data_type FROM information_schema.columns WHERE table_schema IN ('household_video_index','household_video_coverage') OR table_name='openlabel_album_scene' ORDER BY 1,2,ordinal_position").fetchall()
 out['schemas']=db.execute("SELECT nspname FROM pg_namespace WHERE nspname LIKE 'household_video%'").fetchall()
print(json.dumps(out))'''

if __name__ == '__main__':
    result = remote('pumped-piglet', READ, {})
    target = Path('/private/tmp/mmaction2-evidence/sources.json')
    target.write_text(json.dumps(result, indent=2))
    print(json.dumps({'counts': result['counts'], 'schemas': result['schemas'],
                      'examples': [{k: v for k, v in r.items() if k in
                          ('asset', 'samples', 'observation_count', 'original_present', 'frames_present')}
                                   for r in result['examples']], 'saved': str(target)}))
