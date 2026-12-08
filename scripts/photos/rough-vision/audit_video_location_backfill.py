"""Count current video location backfill coverage and recorded Immich locations."""
import argparse
import json
from pathlib import Path
import shlex
import subprocess
from uuid import UUID

from query_video_example import BOOT
from start_handoff import ssh

READ = BOOT + r"""
from uuid import UUID
from source_inputs import native_snapshot

with database() as db:
    db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
    db.execute("SET LOCAL statement_timeout='20s'")
    db.execute("SET LOCAL enable_nestloop=off")
    latest = db.execute('''
        SELECT DISTINCT ON (k.video_id) k.video_id,k.run,k.model,k.window_id
        FROM household_video_action_evaluation.enrichment_result_keys k
        JOIN household_video_action_evaluation.enrichment_runs e USING(run,video_id,version_id)
        JOIN household_video_action_evaluation.video_versions v USING(version_id)
        JOIN household_video_index.partition_data n ON n.asset=k.video_id AND n.source_version=v.source_sha256
        JOIN household_video_index.provenance_data b ON b.asset=k.video_id AND b.binding_digest=v.binding_digest
        WHERE k.model='linked_generic_v1' AND k.scope_kind='video'
        ORDER BY k.video_id,e.committed_at DESC,k.run DESC
    ''').fetchall()
    db.execute("SET LOCAL enable_nestloop=on")
    rows = []
    for start in range(0,len(latest),64):
        page = latest[start:start+64]
        keys = tuple(list(column) for column in zip(*(row[1:] for row in page)))
        locations = db.execute('''
            SELECT request.position, coalesce(saved.context ? 'location_policy',false),
                coalesce(saved.context->'saved_locations'->0,'null'::jsonb)<>'null'::jsonb
            FROM unnest(%s::text[],%s::text[],%s::text[]) WITH ORDINALITY AS request(run,model,window_id,position)
            CROSS JOIN LATERAL (
                SELECT r.result->'shared'->'context' AS context
                FROM household_video_action_evaluation.model_results r
                WHERE r.run=request.run AND r.model=request.model AND r.window_id=request.window_id
                OFFSET 0
            ) saved
        ''',keys).fetchall()
        if len(locations)!=len(page):
            raise ValueError('missing_saved_scope')
        for position,current,has_location in locations:
            rows.append((page[position-1][0],current,has_location))

manifest = set(p['manifest'])
outdated = {str(UUID(asset)) for asset,current,_ in rows if not current}
missing = {str(UUID(asset)) for asset,_,has_location in rows if not has_location}
if missing:
    ids = ','.join("'" + asset + "'::uuid" for asset in sorted(missing))
    sql = '''BEGIN READ ONLY;
        SET LOCAL statement_timeout='15s';
        SELECT a.id::text FROM asset a JOIN asset_exif e ON e."assetId"=a.id
        WHERE a.id IN (''' + ids + ''') AND a."deletedAt" IS NULL AND (
          coalesce(nullif(e.city,''),nullif(e.state,''),nullif(e.country,'')) IS NOT NULL OR (
            e.latitude BETWEEN -90 AND 90 AND e.longitude BETWEEN -180 AND 180
            AND (e.latitude<>0 OR e.longitude<>0)
          ));
        ROLLBACK;
    '''
    cmd = ['/var/lib/household-video/kubectl','--kubeconfig','/var/lib/household-video/kubeconfig',
           '--request-timeout=20s','-n','immich-pilot','exec','-i','deploy/immich-postgres','--',
           'psql','-XqAt','-v','ON_ERROR_STOP=1','-U','immich','-d','immich']
    raw = subprocess.run(cmd,input=sql,text=True,capture_output=True,check=True,timeout=25).stdout
    recorded = {str(UUID(line)) for line in raw.splitlines()}
else:
    recorded = set()
jobs,_ = native_snapshot()
whole_saved = len(rows)
print(json.dumps({
    'native_inventory':len(jobs),
    'whole_video_descriptions':whole_saved,
    'without_current_whole_video_description':len(jobs)-whole_saved,
    'completed_videos_with_old_whole_packet':len(outdated),
    'missing_packet_location_with_recorded_immich_location':len(recorded),
    'old_packet_with_recorded_immich_location':len(recorded & outdated),
    'original_manifest_checked_at':p['manifest_checked_at'],
    'original_backfill_scope':len(manifest),
    'old_packet_inside_manifest':len(outdated & manifest),
    'old_packet_outside_manifest':len(outdated - manifest),
    'recorded_location_inside_manifest':len(recorded & manifest),
    'recorded_location_outside_manifest':len(recorded - manifest),
    'selected_video':{'inside_manifest':p['asset'] in manifest,'old_packet':p['asset'] in outdated,
                      'missing_packet_location':p['asset'] in missing,'recorded_immich_location':p['asset'] in recorded},
}))
"""


def main() -> None:
    """Run read-only counts over all current results and check the original manifest."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', type=Path, required=True)
    parser.add_argument('--asset', type=lambda value: str(UUID(value)), required=True)
    args = parser.parse_args()
    manifest = json.loads(args.manifest.read_bytes())
    candidates = [row['asset'] for row in manifest['description_candidates']
                  if row['whole_video_saved'] and row['scopes_without_gps_adapter']]
    packet = {'manifest': candidates, 'manifest_checked_at':manifest.get('checked_at'),
              'asset': args.asset}
    command = ssh('pumped-piglet') + [shlex.join(['/usr/bin/python3', '-c', READ])]
    try:
        result = subprocess.run(command, input=json.dumps(packet), text=True, capture_output=True,
                                check=True, timeout=220)
    except subprocess.TimeoutExpired:
        raise SystemExit('Location backfill audit exceeded 220 seconds.') from None
    except subprocess.CalledProcessError as error:
        raise SystemExit((error.stderr or 'Location backfill audit failed')[-800:]) from None
    print(json.dumps(json.loads(result.stdout), indent=2))


if __name__ == '__main__':
    main()
