"""Verify the checkout's native location adapter on one saved video, read-only.

Runs these local modules in memory on Piglet: no install, inference or index writes.
Prints only availability, place labels and context counts; no private paths or ASR.
"""
import argparse
import json
from pathlib import Path
import subprocess
from uuid import UUID
from query_video_example import BOOT, remote

MODULES=('rollout_contract','rollout_io','general_contract','general_location_context','general_native_packet')
READ=BOOT+r"""
import types
for name,source in p['modules']:
 module=types.ModuleType(name);sys.modules[name]=module
 exec(compile(source,name+'.py','exec'),module.__dict__)
from source_inputs import native_snapshot
from general_native_packet import saved_context
jobs,_=native_snapshot();job=next(j for j in jobs if j['asset']==p['asset'])
with database() as db:
 db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
 db.execute("SET LOCAL statement_timeout='10s'")
 _,context,_=saved_context({**job,'samples':[]},db)
 saved_scopes=None
 if p['saved_scopes']:
  saved_scopes=db.execute('''
   WITH latest AS (
     SELECT DISTINCT ON (k.scope_kind,k.window_id)
        k.scope_kind,k.window_id,r.result->'shared'->'context' AS context
     FROM household_video_action_evaluation.enrichment_result_keys k
     JOIN household_video_action_evaluation.model_results r USING(run,model,window_id)
     JOIN household_video_action_evaluation.enrichment_runs e USING(run,video_id,version_id)
     JOIN household_video_action_evaluation.video_versions v USING(version_id)
     JOIN household_video_index.partition_data n ON n.asset=k.video_id AND n.source_version=v.source_sha256
     JOIN household_video_index.provenance_data b ON b.asset=k.video_id AND b.binding_digest=v.binding_digest
     WHERE k.video_id=%s AND k.model='linked_generic_v1'
     ORDER BY k.scope_kind,k.window_id,e.committed_at DESC
   )
   SELECT scope_kind,count(*),count(*) FILTER (WHERE context ? 'location_policy'),
          count(*) FILTER (WHERE jsonb_array_length(coalesce(context->'saved_locations','[]'))>0),
          count(*) FILTER (WHERE jsonb_array_length(coalesce(context->'saved_gps_enrichment','[]'))>0)
   FROM latest GROUP BY scope_kind ORDER BY scope_kind
  ''',(p['asset'],)).fetchall()
scope_keys=('kind','count','with_location_adapter','with_recorded_locations','with_saved_gps_enrichment')
result={'coverage_videos':1,'asset':p['asset'],'availability':context['availability'],
 'places':[r.get('place') for r in context['saved_locations'] if r.get('place')],
 'recorded_locations':len(context['saved_locations']),
 'gps_enrichment_sources':[r['source'] for r in context['saved_gps_enrichment']],
 'nearby_candidate_count':sum(len(r.get('nearby_candidates',[])) for r in context['saved_gps_enrichment']),
 'new_location_provider_calls':context['new_location_provider_calls']}
if saved_scopes is not None:
 result['latest_saved_scopes']=[dict(zip(scope_keys,row)) for row in saved_scopes]
print(json.dumps(result))
"""

def main() -> None:
    """Read and verify the exact local adapter without changing the runtime."""
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--asset',required=True,type=lambda value:str(UUID(value)))
    parser.add_argument('--saved-scopes',action='store_true',help='Count location evidence on the newest saved revision of each scope')
    args=parser.parse_args()
    root=Path(__file__).resolve().parent
    packet={'asset':args.asset,'saved_scopes':args.saved_scopes,'modules':[(name,(root/(name+'.py')).read_text()) for name in MODULES]}
    print(json.dumps(remote('pumped-piglet',READ,packet),indent=2))

if __name__=='__main__':
    try:main()
    except subprocess.CalledProcessError as exc:
        raise SystemExit((exc.stderr or 'Remote location read failed')[-1400:]) from None
