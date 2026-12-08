"""Compare source-current saved whole-video summaries with live Immich assignments."""
import argparse
import json
from pathlib import Path
import shlex
import subprocess

from query_video_example import BOOT
from start_handoff import ssh
from rollout_io import seal

READ = BOOT + r"""
from collections import defaultdict
from source_inputs import native_snapshot

def live_assignments():
    sql = '''
        BEGIN READ ONLY;
        SET LOCAL statement_timeout='45s';
        SELECT a.id,p."personGroupId",f.id,a.type='VIDEO'
        FROM asset_face f
        JOIN asset a ON a.id=f."assetId"
        JOIN person p ON p."personGroupId"=f."personGroupId" AND p."ownerId"=a."ownerId"
        WHERE f."deletedAt" IS NULL AND f."isVisible" AND a."deletedAt" IS NULL
          AND (a.type='VIDEO' OR a."originalFileName" LIKE 'cricket-frame-%');
        ROLLBACK;
    '''
    command = ['/var/lib/household-video/kubectl','--kubeconfig','/var/lib/household-video/kubeconfig',
               '--request-timeout=55s','-n','immich-pilot','exec','-i','deploy/immich-postgres','--',
               'psql','-XqAt','-F','|','-v','ON_ERROR_STOP=1','-U','immich','-d','immich']
    result = subprocess.run(command,input=sql,text=True,capture_output=True,timeout=65)
    if result.returncode:
        raise RuntimeError(result.stderr.strip()[:450])
    raw = result.stdout
    originals, frames = defaultdict(set), {}
    for line in raw.splitlines():
        asset,person,face,original = line.split('|')
        if original == 't':
            originals[asset].add((face,person))
        else:
            frames[face]=(asset,person)
    return originals, frames

originals,live_frames = live_assignments()
with database() as db:
    db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
    db.execute("SET LOCAL statement_timeout='25s'")
    db.execute('SET LOCAL enable_nestloop=off')
    latest = db.execute('''
        SELECT DISTINCT ON (k.video_id) k.video_id,k.run,k.model,k.window_id,v.source_sha256,v.binding_digest
        FROM household_video_action_evaluation.enrichment_result_keys k
        JOIN household_video_action_evaluation.enrichment_runs e USING(run,video_id,version_id)
        JOIN household_video_action_evaluation.video_versions v USING(version_id)
        JOIN household_video_index.partition_data n ON n.asset=k.video_id AND n.source_version=v.source_sha256
        JOIN household_video_index.provenance_data b ON b.asset=k.video_id AND b.binding_digest=v.binding_digest
        WHERE k.model='linked_generic_v1' AND k.scope_kind='video'
        ORDER BY k.video_id,e.committed_at DESC,k.run DESC
    ''').fetchall()
    db.execute('SET LOCAL enable_nestloop=on')
    sources = {row[0]:row[4] for row in latest}
    current = {asset:set(originals.get(asset,())) for asset in sources}
    assignments = {asset:[{'face_id':face,'person_id':person,'original_asset':asset,
                           'evidence_scope':'original_video','frame_index':None,'track':None,
                           'observation_id':None,'association':'none','native_identity_state':'native_person_reference'}
                          for face,person in sorted(current[asset])] for asset in sources}
    assets = list(sources)
    for start in range(0,len(assets),96):
        rows = db.execute('''
            SELECT asset,face_id::text,frame_asset::text,evidence->>'source_sha256',
                   sample_receipt.evidence->>'sample_id',sample_receipt.evidence->>'time',receipt_sha256,observed
            FROM household_video_native_faces sample_receipt WHERE asset=ANY(%s)
        ''',(assets[start:start+96],)).fetchall()
        for asset,face,frame,source,sample,at,receipt,observed in rows:
            saved=live_frames.get(face)
            if saved and saved[0]==frame and sources[asset]==source:
                current[asset].add((face,saved[1]))
                assignments[asset].append({'face_id':face,'person_id':saved[1],'frame_asset':frame,
                    'sample_id':sample,'time':float(at),'evidence_scope':'retained_frame','frame_index':None,
                    'track':None,'observation_id':None,'association':'none','native_identity_state':'native_person_reference',
                    'native_receipt_sha256':receipt,'native_observed':observed})
    candidates=[row for row in latest if current[row[0]]]
    missing_people,missing_links,saved_people = set(),set(),set()
    for start in range(0,len(candidates),64):
        page=candidates[start:start+64]
        keys=tuple(list(column) for column in zip(*(row[1:4] for row in page)))
        rows=db.execute('''
            SELECT request.position,saved.links
            FROM unnest(%s::text[],%s::text[],%s::text[]) WITH ORDINALITY AS request(run,model,window_id,position)
            CROSS JOIN LATERAL (
                SELECT r.result->'shared'->'native_face_links' AS links
                FROM household_video_action_evaluation.model_results r
                WHERE r.run=request.run AND r.model=request.model AND r.window_id=request.window_id
                OFFSET 0
            ) saved
        ''',keys).fetchall()
        if len(rows)!=len(page):
            raise ValueError('missing_saved_identity_result')
        for position,links in rows:
            asset=page[position-1][0]
            attached={(link.get('face_id'),link['person_id']) for link in (links or []) if link.get('person_id')}
            people={person for _,person in attached}
            if {person for _,person in current[asset]}-people:
                missing_people.add(asset)
            if current[asset]-attached:
                missing_links.add(asset)
            if current[asset] & attached:
                saved_people.add(asset)
jobs,_=native_snapshot()
inventory={job['asset'] for job in jobs}
summary={
    'inventory_videos':len(inventory),
    'latest_whole_video_summaries':len(latest),
    'without_current_whole_video_summary':len(inventory-set(sources)),
    'summarized_with_live_native_person_assignments':len(candidates),
    'summarized_with_original_asset_person_assignments':len(set(originals)&set(sources)),
    'summarized_missing_at_least_one_assigned_person':len(missing_people),
    'summarized_missing_at_least_one_verified_face_link':len(missing_links),
    'summarized_with_at_least_one_exact_current_face_link':len(saved_people),
    'original_asset_person_assignments_without_current_summary':len((set(originals)&inventory)-set(sources)),
}
if p.get('manifest'):
    jobs_by_asset={job['asset']:job for job in jobs}
    summary['manifest']=[{'asset':asset,'base_run':run,'source_sha256':sha,'binding_digest':binding,
                         'source_version':jobs_by_asset[asset]['source_version'],
                         'face_links':sorted(assignments[asset],key=lambda link: link['face_id'])}
                        for asset,run,_,_,sha,binding in latest
                        if asset in missing_links and asset in jobs_by_asset]
print(json.dumps(summary))
"""


def main() -> None:
    """Use existing protected PostgreSQL and Immich routes for a read-only audit."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest',type=Path,help='Write a private, frozen catch-up manifest')
    args=parser.parse_args()
    command = ssh('pumped-piglet') + [shlex.join(['/usr/bin/python3', '-c', READ])]
    try:
        result = subprocess.run(command,input=json.dumps({'manifest':bool(args.manifest)}),
                                text=True,capture_output=True,check=True,timeout=290)
    except subprocess.TimeoutExpired:
        raise SystemExit('Identity audit exceeded 290 seconds.') from None
    except subprocess.CalledProcessError as error:
        raise SystemExit((error.stderr or 'Identity audit failed')[-900:]) from None
    summary=json.loads(result.stdout)
    if args.manifest:
        manifest=summary.pop('manifest')
        seal(args.manifest,json.dumps(manifest,separators=(',',':')).encode())
        summary['manifest_entries']=len(manifest)
    print(json.dumps(summary,indent=2))


if __name__ == '__main__':
    main()
