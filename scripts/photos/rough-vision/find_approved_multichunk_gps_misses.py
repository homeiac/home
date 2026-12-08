"""Find multi-chunk summaries with recorded location missing in an approved GPS campaign."""
import argparse
import json
from pathlib import Path, PurePosixPath
import shlex
import subprocess

from enrichment_client import ssh
from enrichment_repository import encoded
from rollout_io import seal

QUERY = r'''
import json,pathlib,subprocess,sys
from uuid import UUID
root=pathlib.Path(json.load(sys.stdin)['base'])
sys.path.insert(0,str(root))
from enrichment_server import connect
from enrichment_repository import SCHEMA
config=json.loads((root/'general-config.json').read_bytes())
if not config['profile'].startswith('general-gps-backfill-'):
 raise ValueError('approved_gps_profile_required')
ids=','.join("'" + str(UUID(asset)) + "'::uuid" for asset in config['refresh_assets'])
recorded_sql=("BEGIN READ ONLY; SET LOCAL statement_timeout='8s'; "
  "SELECT a.id::text FROM asset a JOIN asset_exif e ON e.\"assetId\"=a.id "
  "WHERE a.\"deletedAt\" IS NULL AND a.id IN ("+ids+") "
  "AND (coalesce(nullif(e.city,''),nullif(e.state,''),nullif(e.country,'')) IS NOT NULL OR ("
  "e.latitude BETWEEN -90 AND 90 AND e.longitude BETWEEN -180 AND 180 "
  "AND (e.latitude<>0 OR e.longitude<>0))); ROLLBACK;")
cmd=['/var/lib/household-video/kubectl','--kubeconfig','/var/lib/household-video/kubeconfig',
     '--request-timeout=15s','-n','immich-pilot','exec','-i','deploy/immich-postgres','--',
     'psql','-XqAt','-v','ON_ERROR_STOP=1','-U','immich','-d','immich']
recorded=[str(UUID(x)) for x in subprocess.run(cmd,input=recorded_sql,text=True,capture_output=True,check=True,timeout=20).stdout.split()]
with connect() as db,db.transaction():
 db.execute('SET TRANSACTION READ ONLY')
 db.execute("SET LOCAL statement_timeout='16s'")
 db.execute("SET LOCAL enable_nestloop=off")
 rows=db.execute(f"""WITH picked AS (
   SELECT DISTINCT ON(k.video_id) k.video_id,k.run,v.source_sha256,v.binding_digest
   FROM {SCHEMA}.enrichment_result_keys k JOIN {SCHEMA}.enrichment_runs e USING(run,video_id,version_id)
   JOIN {SCHEMA}.video_versions v USING(video_id,version_id)
   JOIN household_video_index.partition_data n ON n.asset=k.video_id AND n.source_version=v.source_sha256
   JOIN household_video_index.provenance_data b ON b.asset=k.video_id AND b.binding_digest=v.binding_digest
   WHERE k.video_id=ANY(%s) AND k.model='linked_generic_v1' AND k.window_id='video'
   ORDER BY k.video_id,e.committed_at DESC,k.run DESC
 )
 SELECT p.video_id,p.run,p.source_sha256,p.binding_digest
 FROM picked p WHERE NOT EXISTS(SELECT 1 FROM {SCHEMA}.rough_campaign_sources c
    WHERE c.asset=p.video_id AND c.status IN ('pending','running') AND c.profile LIKE 'general-%%')
 """,(recorded,)).fetchall()
 db.execute("SET LOCAL enable_nestloop=on")
 misses=[]
 for start in range(0,len(rows),64):
  page=[row for row in rows[start:start+64] if list(row[2:])==config['refresh_bindings'].get(row[0])]
  if not page:continue
  for run,has_location,children in db.execute(f"""SELECT request.run,
   coalesce(r.result#>'{{shared,context,saved_locations,0}}' <> 'null'::jsonb,false),
   (SELECT count(*) FROM {SCHEMA}.result_dependencies d
    WHERE (d.run,d.model,d.window_id)=(r.run,r.model,r.window_id)
      AND d.parent_model='linked_generic_v1' AND d.parent_window<>'video')
   FROM unnest(%s::text[]) request(run)
   CROSS JOIN LATERAL (SELECT * FROM {SCHEMA}.model_results r WHERE r.run=request.run
     AND r.model='linked_generic_v1' AND r.window_id='video' OFFSET 0) r""",([row[1] for row in page],)).fetchall():
   if not has_location and children>=2:
    source=next(item for item in page if item[1]==run)
    misses.append({'asset':source[0],'run':run,'sha':source[2],'binding':source[3],'children':children})
 print(json.dumps({'approved':len(config['refresh_assets']),'current_whole_summaries_without_active_campaign':len(rows),
                   'candidates':sorted(misses,key=lambda x:(x['children'],x['asset']))}))
'''

def main() -> None:
    """Keep candidate IDs and source bindings in a private immutable output."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', required=True, type=PurePosixPath,
                        help='Installed Piglet coordinator release for the approved GPS campaign')
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    command = ssh('pumped-piglet') + [shlex.join(['/usr/bin/python3', '-c', QUERY])]
    result = subprocess.run(command, input=json.dumps({'base':str(args.base)}),
                            text=True, capture_output=True, timeout=85)
    if result.returncode:
        raise SystemExit(result.stderr[-1200:])
    value = json.loads(result.stdout)
    seal(args.output, encoded(value))
    print(json.dumps({
        'approved':value['approved'],
        'current_whole_summaries_without_active_campaign':value['current_whole_summaries_without_active_campaign'],
        'multichunk_location_misses':len(value['candidates']),
        'scope_sizes':sorted({candidate['children'] for candidate in value['candidates']}),
    }))


if __name__ == '__main__':
    main()
