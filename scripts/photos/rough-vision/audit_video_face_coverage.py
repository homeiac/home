"""Read full-library retained-frame/native-face coverage independently of GPS.

No uploads, recognition jobs, state changes or inference. A zero-face result is
only detection-complete when Immich has its native processing completion marker.
This marker does not prove recognition/clustering completion or a person match.

Usage: python3 scripts/photos/rough-vision/audit_video_face_coverage.py --output PRIVATE_PATH
Connection credentials come from the existing protected service, never arguments.
"""
import argparse
import json
import subprocess
from pathlib import Path
from query_video_example import BOOT,remote
from enrichment_repository import encoded

READ=BOOT+r'''
from source_inputs import native_snapshot
jobs,_=native_snapshot()
with database() as db:
 db.execute('SET TRANSACTION READ ONLY')
 db.execute("SET LOCAL statement_timeout='15s'")
 columns=db.execute("SELECT table_schema,table_name,column_name FROM information_schema.columns WHERE (table_schema='household_video_index' AND table_name IN ('frame_data','partition_data')) OR (table_schema='public' AND table_name='household_video_action_sources') ORDER BY 1,2,ordinal_position").fetchall()
 frames=db.execute('SELECT asset,count(*) FROM household_video_index.frame_data GROUP BY asset').fetchall()
 native=db.execute("SELECT f.asset,f.frame_asset::text,f.sample_id,f.evidence->'native'->>'state' FROM household_video_native_face_frames f JOIN household_video_index.partition_data n ON n.asset=f.asset AND n.source_version=f.evidence->>'source_sha256'").fetchall()
 states=db.execute('SELECT face_status,count(*) FROM household_video_action_sources GROUP BY face_status').fetchall()
k=['/var/lib/household-video/kubectl','--kubeconfig','/var/lib/household-video/kubeconfig','-n','immich-pilot','exec','-i','deploy/immich-postgres','--','psql','-XAt','-v','ON_ERROR_STOP=1','-U','immich','-d','immich']
sql="BEGIN READ ONLY; SELECT coalesce(json_agg(q),'[]') FROM (SELECT a.id::text,a.visibility,j.\"facesRecognizedAt\" IS NOT NULL AS detection_complete,count(f.id) AS faces,count(coalesce(to_jsonb(f)->>'personGroupId',to_jsonb(f)->>'personId')) AS assigned_faces FROM asset a LEFT JOIN asset_job_status j ON j.\"assetId\"=a.id LEFT JOIN asset_face f ON f.\"assetId\"=a.id WHERE a.\"originalFileName\" LIKE 'cricket-frame-%' AND a.\"deletedAt\" IS NULL GROUP BY a.id,a.visibility,j.\"facesRecognizedAt\") q;"
out=subprocess.check_output(k+['-c',sql],text=True,timeout=25)
immich=json.loads(out[out.index('['):])
unit=subprocess.check_output(['systemctl','show','household-mmaction-faces.service','-p','Id,ActiveState,MainPID,NRestarts,ExecStart'],text=True)
bound={r[1] for r in native};by={r['id']:r for r in immich};videos={r[0] for r in native}
summary={'inventory_videos':len(jobs),'videos_with_retained_frames':len(frames),
 'retained_frame_rows':sum(r[1] for r in frames),'videos_with_native_frame_links':len(videos),
 'native_frame_links':len(native),'distinct_native_frame_assets':len(bound),
 'native_linked_assets_missing_in_immich':len(bound-set(by)),
 'linked_frames_with_detection_completion':sum(by[i]['detection_complete'] for i in bound if i in by),
 'linked_archived_frames':sum(by[i]['visibility']=='archive' for i in bound if i in by),
 'all_analysis_frame_assets_in_immich':len(immich),
 'analysis_frames_not_in_current_pg_links':len(set(by)-bound),
 'gps_filter_used':False,'jobs_enqueued':0,
 'recognition_completion_verified':False}
print(json.dumps({'summary':summary,'columns':columns,'retained_by_video':frames,
 'native_frames':native,'immich_frames':immich,'face_source_states':states,'service':unit}))
'''

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    try:value=remote('pumped-piglet',READ,{})
    except subprocess.TimeoutExpired:
        raise SystemExit('Read-only audit exceeded the transport timeout; no jobs were enqueued.') from None
    except subprocess.CalledProcessError as exc:
        raise SystemExit((exc.stderr or 'read-only audit failed')[-1800:]) from None
    args.output.parent.mkdir(parents=True,exist_ok=True);args.output.write_bytes(encoded(value));args.output.chmod(0o600)
    print(json.dumps({'summary':value['summary'],'face_source_states':value['face_source_states'],'service':value['service']},indent=2))
