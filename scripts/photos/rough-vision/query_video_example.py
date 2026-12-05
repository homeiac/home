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
   jsonb_array_length(r.result->'shared'->'native_face_links') faces,
   jsonb_array_length(r.result->'scope'->'actors') actors """+base+"""
   AND k.scope_kind='video'
   AND jsonb_array_length(r.result->'shared'->'native_face_links')>0
   AND jsonb_array_length(r.result->'scope'->'actors')>0
   ORDER BY k.video_id,e.committed_at DESC""").fetchall()
  rows.sort(key=lambda r:(min((r[2] or {}).get('supported_pose_observations',0),100), min(r[3],30)),reverse=True)
  result={'coverage_videos':coverage,'candidates':[dict(zip(('asset','description','reuse','faces','actors'),r)) for r in rows[:5]]}
 else:
  rows=db.execute('SELECT k.run,k.scope_kind,k.window_id,r.result '+base+' AND k.video_id=%s ORDER BY e.committed_at DESC',(p['asset'],)).fetchall()
  result={'coverage_videos':coverage,'asset':p['asset'],'results':[dict(zip(('run','kind','window','result'),r)) for r in rows]}
 print(json.dumps(result))
'''

def query(asset: str | None = None) -> dict:
    """Return current saved results over the existing read-only route."""
    return remote('pumped-piglet', READ, {'asset':asset})

if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--asset')
    parser.add_argument('--output',type=Path)
    args=parser.parse_args()
    try:
        value=query(args.asset)
    except subprocess.CalledProcessError as exc:
        raise SystemExit((exc.stderr or 'Remote read failed').strip()) from None
    raw=json.dumps(value,indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
        args.output.write_text(raw)
        args.output.chmod(0o600)
        print(json.dumps({'output':str(args.output),'coverage_videos':value['coverage_videos']}))
    else:
        print(raw)
