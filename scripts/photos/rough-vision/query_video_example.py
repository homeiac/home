"""Read source-current video and chunk descriptions; never run model work.

Usage: python3 scripts/photos/rough-vision/query_video_example.py [--asset UUID]
The existing Piglet transport and protected PostgreSQL service supply access.
"""
import argparse
import json
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'server-migration'))
from start_handoff import remote

BOOT = r'''
import json, re, subprocess, sys
p=json.load(sys.stdin)
unit=subprocess.check_output(['systemctl','show','household-mmaction-library','-p','ExecStart'],text=True)
sys.path.insert(0,re.search(r'/usr/bin/python3 (\S+)/library.py',unit)[1])
from source_inputs import database
'''
READ = BOOT + r'''
schema='household_video_action_evaluation'
with database() as db:
 db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
 db.execute("SET LOCAL statement_timeout='20s'")
 if p.get('kind')=='legacy':
  if not p.get('asset'):raise ValueError('legacy_requires_asset')
  import pathlib,sqlite3
  from source_inputs import native_snapshot
  jobs,_=native_snapshot();job=next(j for j in jobs if j['asset']==p['asset'])
  current=db.execute('SELECT to_jsonb(a) FROM household_video_current_actions a WHERE asset=%s',(p['asset'],)).fetchone()
  if current is None:raise ValueError('saved_actions_required')
  action=current[0];shared={k:action[k] for k in ('asset','source_version','source_sha256','binding_digest')}
  payload=json.loads(pathlib.Path(job['evidence_manifest']).read_bytes())['payload']
  if payload['source_sha256']!=shared['source_sha256'] or job['source_version']!=shared['source_version']:raise ValueError('source_changed')
  path,_,size,*_=json.loads(job['source_version']);suffix=path.removeprefix('/external/gphotos/')
  audio=[]
  ledger=pathlib.Path('/local-3TB-backup/photo-enrichment/audio-story/ledger.sqlite3')
  with sqlite3.connect(ledger.as_uri()+'?mode=ro',uri=True) as saved:
   saved.row_factory=sqlite3.Row;saved.execute('PRAGMA query_only=ON')
   for r in saved.execute('SELECT id,path,aliases,visual_summary,audio_state,transcript,audio_hash,language FROM jobs WHERE size_bytes=?',(size,)):
    value=dict(r)
    if any(q==suffix or q.endswith('/'+suffix) for q in [value['path'],*json.loads(value['aliases'] or '[]')]):audio.append(value)
  shared['context']={'saved_audio':audio,'binding':'path_alias_and_size_hint'}
  caption=next((a['visual_summary'] for a in audio if a.get('visual_summary')),None)
  if not caption:raise ValueError('saved_caption_required')
  windows=sorted({(w['start'],w['end']) for w in action['evidence']['windows']})
  bounds=[('video',payload['samples'][0]['time'],payload['samples'][-1]['time'],caption)]
  bounds += [(f'actor-window-{i:03d}',start,end,'No saved narrative description for this actor window.') for i,(start,end) in enumerate(windows)]
  results=[{'run':action['digest'],'kind':'video' if id=='video' else 'chunk','window':id,
    'result':{'scope':{'id':id,'start':start,'end':end,'description':{'value':text},
      'coverage_caveat':'Legacy whole-video caption is matched by path/alias and size. Chunks are saved actor-window bounds, not newly inferred events.'},
      'shared':shared,'review_annotations':[],'source_kind':'legacy_caption_and_saved_actor_windows'}} for id,start,end,text in bounds]
  print(json.dumps({'asset':p['asset'],'description_kind':'legacy','coverage_videos':1,'coverage_basis':'one explicitly selected video; saved caption and actor windows','results':results}));sys.exit(0)
 if p.get('coverage'):
  result={}
  for name,sql in {
   'native_faces':"SELECT count(*),count(DISTINCT asset) FROM household_video_native_faces",
   'source_current_native_faces':"SELECT count(*),count(DISTINCT f.asset) FROM household_video_native_faces f JOIN household_video_index.partition_data n ON n.asset=f.asset AND n.source_version=f.evidence->>'source_sha256'",
   'current_actions':"SELECT count(*) FROM household_video_current_actions",
   'face_examples':"SELECT f.asset,count(*),bool_and(n.source_version=f.evidence->>'source_sha256') FROM household_video_native_faces f LEFT JOIN household_video_index.partition_data n USING(asset) GROUP BY f.asset ORDER BY count(*) DESC LIMIT 5",
   'face_description_coverage':f"SELECT f.asset,(SELECT count(*) FROM {schema}.enrichment_result_keys k WHERE k.video_id=f.asset),(SELECT count(*) FROM {schema}.model_results r WHERE r.result->>'asset'=f.asset),(SELECT count(*) FROM {schema}.rough_outputs r WHERE r.asset=f.asset AND r.evidence ? 'scene') FROM (SELECT DISTINCT asset FROM household_video_native_faces) f",
   'context_tables':"SELECT table_name FROM information_schema.tables WHERE table_schema='public' AND table_name IN ('photo_context','enriched_media')"
  }.items():result[name]=db.execute(sql).fetchall()
  print(json.dumps(result));sys.exit(0)
 if p.get('kind')=='specialist':
  base=f"""FROM {schema}.current_rough_campaign_outputs r JOIN {schema}.rough_tasks t ON t.id=r.task
   WHERE t.kind IN ('video','enrich')"""
  coverage=db.execute('SELECT count(DISTINCT r.asset) '+base+" AND t.kind='video'").fetchone()[0]
  if not p.get('asset'):
   rows=db.execute("SELECT r.asset,r.evidence->>'scene',count(f.face_id) "+base.replace("WHERE", "JOIN household_video_native_faces f ON f.asset=r.asset AND f.evidence->>'source_sha256'=r.source_sha256 WHERE",1)+" AND t.kind='video' AND NOT(r.asset=ANY(%s)) GROUP BY r.asset,r.evidence->>'scene' ORDER BY count(f.face_id) DESC LIMIT 5",(p.get('exclude',[]),)).fetchall()
   result={'coverage_videos':coverage,'description_kind':'specialist','candidates':[dict(zip(('asset','description','faces'),r)) for r in rows]}
  else:
   rows=db.execute('SELECT r.digest,t.kind,r.scope,r.evidence '+base+' AND r.asset=%s ORDER BY r.observed DESC',(p['asset'],)).fetchall()
   results=[]
   for digest,kind,scope,e in rows:
    results.append({'run':digest,'kind':'video' if kind=='video' else 'chunk','window':scope,
     'result':{'scope':{'id':'video' if kind=='video' else scope,'start':e['start'],'end':e['end'],
       'description':{'value':e['scene']},'coverage_caveat':e['coverage_caveat']},
       'shared':{**{k:e[k] for k in ('asset','source_sha256','binding_digest','source_version')},'context':{}},
       'source_kind':'saved_cricket_specialist','review_annotations':[]}})
   result={'coverage_videos':coverage,'description_kind':'specialist','asset':p['asset'],'results':results}
  print(json.dumps(result));sys.exit(0)
 base=f"""FROM {schema}.enrichment_result_keys k
 JOIN {schema}.model_results r USING(run,model,window_id)
 JOIN {schema}.enrichment_runs e USING(run,video_id,version_id)
 JOIN {schema}.video_versions v ON v.version_id=k.version_id
 JOIN household_video_index.partition_data n ON n.asset=k.video_id AND n.source_version=v.source_sha256
 JOIN household_video_index.provenance_data b ON b.asset=k.video_id AND b.binding_digest=v.binding_digest
 WHERE k.model='linked_generic_v1' """
 coverage=db.execute('SELECT count(DISTINCT k.video_id) '+base+" AND k.scope_kind='video'").fetchone()[0]
 if not p.get('asset'):
  rows=db.execute("""SELECT DISTINCT ON(k.video_id) k.video_id,
   r.result->'scope'->'description'->>'value',
   r.result->'shared'->'reuse',
   (SELECT count(*) FROM household_video_native_faces f
    WHERE f.asset=k.video_id AND f.evidence->>'source_sha256'=v.source_sha256) faces,
   jsonb_array_length(r.result->'scope'->'actors') actors """+base+"""
   AND k.scope_kind='video'
   AND EXISTS(SELECT 1 FROM household_video_native_faces f WHERE f.asset=k.video_id AND f.evidence->>'source_sha256'=v.source_sha256)
   AND EXISTS(SELECT 1 FROM household_video_current_actions a WHERE a.asset=k.video_id AND a.source_sha256=v.source_sha256 AND a.binding_digest=v.binding_digest)
   AND NOT (k.video_id=ANY(%s))
   ORDER BY k.video_id,e.committed_at DESC""",(p.get('exclude',[]),)).fetchall()
  rows.sort(key=lambda r:(min((r[2] or {}).get('supported_pose_observations',0),100), min(r[3],30)),reverse=True)
  result={'coverage_videos':coverage,'candidates':[dict(zip(('asset','description','reuse','faces','actors'),r)) for r in rows[:5]]}
 else:
  rows=db.execute('SELECT k.run,k.scope_kind,k.window_id,r.result '+base+' AND k.video_id=%s ORDER BY e.committed_at DESC',(p['asset'],)).fetchall()
  result={'coverage_videos':coverage,'asset':p['asset'],'results':[dict(zip(('run','kind','window','result'),r)) for r in rows]}
 print(json.dumps(result))
'''

def query(asset: str | None = None, exclude: list[str] | None = None, kind: str = 'general', coverage: bool = False) -> dict:
    """Return current saved results over the existing read-only route."""
    return remote('pumped-piglet', READ, {'asset':asset,'exclude':exclude or [],'kind':kind,'coverage':coverage})

if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--asset')
    parser.add_argument('--kind',choices=['general','specialist','legacy'],default='general')
    parser.add_argument('--coverage',action='store_true')
    parser.add_argument('--exclude',action='append',default=[],help='Exclude an already reviewed asset from candidate selection')
    parser.add_argument('--output',type=Path)
    args=parser.parse_args()
    try:
        value=query(args.asset,args.exclude,args.kind,args.coverage)
    except subprocess.CalledProcessError as exc:
        raise SystemExit((exc.stderr or 'Remote read failed').strip()) from None
    raw=json.dumps(value,indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
        args.output.write_text(raw)
        args.output.chmod(0o600)
        print(json.dumps({'output':str(args.output),'coverage_videos':value.get('coverage_videos')}))
    else:
        print(raw)
