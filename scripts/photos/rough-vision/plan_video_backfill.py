"""Plan GPS-description and archived-keyframe backfills without enqueueing work.

The manifest contains asset IDs and source digests, not private descriptions.
Old adapter results are candidates for location preflight, not proof GPS exists.
"""
import argparse,json,os
from pathlib import Path
from query_video_example import BOOT,remote

READ=BOOT+r'''
from collections import defaultdict
from source_inputs import native_snapshot
from uuid import UUID
jobs,_=native_snapshot();schema='household_video_action_evaluation'
with database() as db:
 db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
 db.execute("SET LOCAL statement_timeout='20s'")
 rows=db.execute(f"""SELECT DISTINCT ON(k.video_id,k.scope_kind,r.result->'scope'->>'id')
 k.video_id,k.scope_kind,r.result->'scope'->>'id',v.source_sha256,v.binding_digest,
 coalesce(r.result->'shared'->'context' ? 'location_policy',false)
 FROM {schema}.enrichment_result_keys k JOIN {schema}.model_results r USING(run,model,window_id)
 JOIN {schema}.enrichment_runs e USING(run,video_id,version_id)
 JOIN {schema}.video_versions v USING(version_id)
 JOIN household_video_index.partition_data n ON n.asset=k.video_id AND n.source_version=v.source_sha256
 JOIN household_video_index.provenance_data b ON b.asset=k.video_id AND b.binding_digest=v.binding_digest
 WHERE k.model='linked_generic_v1' ORDER BY k.video_id,k.scope_kind,r.result->'scope'->>'id',e.committed_at DESC""").fetchall()
 frames=db.execute("SELECT DISTINCT f.asset,f.frame_asset::text FROM household_video_native_face_frames f JOIN household_video_index.partition_data n ON n.asset=f.asset AND n.source_version=f.evidence->>'source_sha256'").fetchall()
 checked=str(db.execute('SELECT current_timestamp').fetchone()[0])
by=defaultdict(list)
for row in rows:by[row[0]].append(row)
description=[]
for asset,scopes in sorted(by.items()):
 whole=any(r[1]=='video' for r in scopes);missing=[r[2] for r in scopes if not r[5]]
 description.append({'asset':asset,'source_sha256':scopes[0][3],'binding_digest':scopes[0][4],
  'whole_video_saved':whole,'saved_chunks':sum(r[1]=='chunk' for r in scopes),
  'scopes_without_gps_adapter':missing,'action':'location_preflight_then_refresh' if missing else 'already_current_adapter'})
ids=sorted({str(UUID(r[1])) for r in frames});archived=[]
if ids:
 sql="BEGIN READ ONLY;SELECT coalesce(json_agg(id::text),'[]') FROM asset WHERE visibility='archive' AND id IN ("+','.join("'"+v+"'" for v in ids)+")"
 k=['/var/lib/household-video/kubectl','--kubeconfig','/var/lib/household-video/kubeconfig','-n','immich-pilot','exec','-i','deploy/immich-postgres','--','psql','-XAt','-v','ON_ERROR_STOP=1','-U','immich','-d','immich','-c',sql]
 raw=subprocess.check_output(k,text=True);archived=json.loads(raw[raw.index('['):])
face_by=defaultdict(list)
for asset,frame in frames:
 if frame in archived:face_by[asset].append(frame)
summary={'native_inventory':len(jobs),'videos_with_current_general_results':len(by),
 'whole_video_descriptions':sum(r['whole_video_saved'] for r in description),
 'chunk_only_videos':sum(not r['whole_video_saved'] for r in description),
 'description_backfill_candidates':sum(bool(r['scopes_without_gps_adapter']) for r in description),
 'already_current_adapter':sum(not r['scopes_without_gps_adapter'] for r in description),
 'videos_without_current_general_results':len(jobs)-len(by),
 'videos_with_archived_keyframes':len(face_by),'archived_keyframes':len(archived),
 'enqueued_jobs':0,'new_model_calls':0}
print(json.dumps({'checked_at':checked,'summary':summary,'description_candidates':description,
 'face_candidates':[{'asset':a,'frame_assets':sorted(ids)} for a,ids in sorted(face_by.items())],
 'policy':'Read-only plan. Inspect GPS availability per candidate before model work; preserve old revisions. Chunk-only work is incomplete, not completed whole-video coverage. No library-wide execution authorized by this plan.'}))
'''
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();os.umask(0o077);value=remote('pumped-piglet',READ,{})
    args.output.parent.mkdir(parents=True,exist_ok=True);args.output.write_text(json.dumps(value,indent=2));args.output.chmod(0o600)
    print(json.dumps({'checked_at':value['checked_at'],**value['summary']},indent=2))
