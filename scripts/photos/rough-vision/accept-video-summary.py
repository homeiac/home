#!/usr/bin/env python3
"""Compare the live video-summary command with its saved authorities."""

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from uuid import UUID

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/'server-migration'))
from start_handoff import remote

PROBE = r'''
import hashlib,json,os,subprocess,sys
from pathlib import Path
from uuid import UUID

sys.path.insert(0,'/var/lib/household-video/coordinator-v1/pg-client/current')
import psycopg
os.environ['PGSERVICEFILE']='/etc/photo-enrichment/pg_service.conf'
os.environ['PGPASSFILE']='/etc/photo-enrichment/pgpass'
assets=[str(UUID(x)) for x in json.load(sys.stdin)['assets']]
s='household_video_action_evaluation'
n='household_video_index'
output={}
with psycopg.connect(service='photo_pipeline',connect_timeout=10) as db:
    db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
    db.execute("SET LOCAL statement_timeout='12s'")
    for asset in assets:
        row=db.execute(f"""
            SELECT k.run,k.version_id::text,v.source_sha256,v.binding_digest,r.receipt_sha256,r.result,
                   extract(epoch from e.committed_at)::double precision
            FROM {s}.enrichment_result_keys k
            JOIN {s}.enrichment_runs e USING(run,video_id,version_id)
            JOIN {s}.video_versions v USING(video_id,version_id)
            JOIN {s}.model_results r USING(run,model,window_id)
            JOIN {n}.partitions p ON p.asset=k.video_id AND p.source_version=v.source_sha256
            JOIN {n}.provenance_data b ON b.asset=k.video_id AND b.binding_digest=v.binding_digest
            WHERE k.video_id=%s AND k.model='linked_generic_v1' AND k.window_id='video'
            ORDER BY e.committed_at DESC,k.run DESC LIMIT 1
        """,(asset,)).fetchone()
        if not row:
            output[asset]=None
            continue
        run,version,source,binding,sha,value,published=row
        clips=db.execute(f"""
            SELECT d.parent_run,d.parent_window,r.receipt_sha256,r.result->'scope',
                   r.result#>'{{shared,native_face_links}}',r.result->'review_annotations'
            FROM {s}.result_dependencies d
            JOIN {s}.enrichment_result_keys k
              ON (k.run,k.model,k.window_id,k.video_id,k.version_id)=
                 (d.parent_run,d.parent_model,d.parent_window,d.video_id,d.version_id)
            JOIN {s}.model_results r
              ON (r.run,r.model,r.window_id)=(k.run,k.model,k.window_id)
            WHERE d.run=%s AND d.model='linked_generic_v1' AND d.window_id='video'
              AND d.video_id=%s AND d.version_id=%s AND k.scope_kind='chunk'
              AND k.model='linked_generic_v1'
            ORDER BY d.parent_window,(d.parent_run=%s) DESC,d.parent_run DESC
        """,(run,asset,version,run)).fetchall()
        members={child['chunk_id']:child['run'] for child in value.get('child_revisions',[])
                 if child['status']=='complete'}
        selected={}
        for clip in clips:
            if not members or members.get(clip[1])==clip[0]:
                selected.setdefault(clip[1],clip)
        if members and selected.keys()!=members.keys():
            raise ValueError('published_child_membership_inconsistent')
        context=db.execute(f"""
            SELECT c.kind,c.reference FROM {s}.result_context l
            JOIN {s}.context_references c USING(context_id,video_id,version_id)
            WHERE l.run=%s AND l.model='linked_generic_v1' AND l.window_id='video'
              AND l.video_id=%s AND l.version_id=%s
        """,(run,asset,version)).fetchall()
        frames=db.execute(f'SELECT to_jsonb(f) FROM {n}.frames f WHERE asset=%s',(asset,)).fetchall()
        observations=db.execute(f'SELECT to_jsonb(o) FROM {n}.observations o WHERE asset=%s',(asset,)).fetchall()
        actions=db.execute("""
            SELECT to_jsonb(r) FROM household_video_current_actions r
            WHERE asset=%s AND source_sha256=%s AND binding_digest=%s
        """,(asset,source,binding)).fetchall()
        specialist=db.execute(f"""
            SELECT to_jsonb(r) FROM {s}.current_rough_visibility r
            WHERE asset=%s AND source_sha256=%s AND binding_digest=%s
        """,(asset,source,binding)).fetchall()
        frame_assets=db.execute("""
            SELECT f.frame_asset::text,f.sample_id,to_jsonb(f),
                   coalesce(f.evidence->'time',f.evidence#>'{sample,time}')
            FROM household_video_native_face_frames f
            WHERE f.asset=%s AND f.evidence->>'source_sha256'=%s
              AND f.evidence->>'binding_digest'=%s
        """,(asset,source,binding)).fetchall()
        faces=db.execute("""
            SELECT to_jsonb(f) || jsonb_build_object('person_id',f.evidence->'person_id',
                                                    'current_identity',to_jsonb(i))
            FROM household_video_native_faces f
            LEFT JOIN household_video_native_face_identity_current i
              ON i.asset=f.asset AND i.source_version=f.source_version
             AND i.face_id=f.face_id AND i.frame_asset=f.frame_asset
            WHERE f.asset=%s AND f.evidence->>'source_sha256'=%s
        """,(asset,source)).fetchall()
        backfills=db.execute(f"""
            SELECT t.profile,k.run,r.receipt_sha256,r.result,
               coalesce((SELECT jsonb_agg(jsonb_build_array(c.kind,c.reference))
                 FROM {s}.result_context l JOIN {s}.context_references c USING(context_id,video_id,version_id)
                 WHERE (l.run,l.model,l.window_id,l.video_id,l.version_id)=
                       (k.run,k.model,k.window_id,k.video_id,k.version_id)),'[]'::jsonb)
            FROM {s}.rough_tasks t
            JOIN {s}.enrichment_result_keys k ON k.run='general-'||t.id
              AND k.video_id=t.asset AND k.model='linked_generic_v1' AND k.window_id='video'
            JOIN {s}.model_results r ON (r.run,r.model,r.window_id)=(k.run,k.model,k.window_id)
            WHERE k.video_id=%s AND k.version_id=%s AND t.status='complete'
              AND (t.kind='general_backfill' OR t.profile LIKE '%%backfill-%%')
        """,(asset,version)).fetchall()
        prep=db.execute(f"""
            WITH RECURSIVE ancestry(run,depth) AS (
                VALUES (%s::text,0)
                UNION ALL
                SELECT d.parent_run,a.depth+1 FROM ancestry a
                JOIN {s}.result_dependencies d ON d.run=a.run
                WHERE d.model='linked_generic_v1' AND d.window_id='video'
                  AND d.parent_model=d.model AND d.parent_window=d.window_id
                  AND d.video_id=%s AND d.version_id=%s AND a.depth<8
            )
            SELECT prepared.payload->>'parent',prepared.payload->>'input_digest'
            FROM ancestry a JOIN {s}.rough_tasks summary ON summary.id=substring(a.run FROM 9)
            JOIN {s}.rough_tasks prepared ON prepared.profile=summary.profile AND prepared.asset=summary.asset
                AND prepared.payload->>'parent'=summary.payload->>'parent'
            WHERE summary.kind='general_video' AND prepared.kind='general_prepare' AND prepared.status='complete'
              AND summary.asset=%s AND prepared.payload->>'source_sha256'=%s
              AND prepared.payload->>'binding_digest'=%s
            ORDER BY a.depth,prepared.updated DESC LIMIT 1
        """,(run,asset,version,asset,source,binding)).fetchone()
        packet=None
        if prep:
            path,digest=prep
            try:
                raw=Path(path).read_bytes()
                if hashlib.sha256(raw).hexdigest()!=digest:
                    raise ValueError('authority_preparation_digest')
                packet={'sha256':digest,'value':json.loads(raw)}
            except FileNotFoundError:
                pass
        output[asset]=dict(run=run,version=version,source=source,binding=binding,sha=sha,published=published,
            value=value,clips=list(selected.values()),context=context,packet=packet,
            frames=[x[0] for x in frames],observations=[x[0] for x in observations],
            actions=[x[0] for x in actions],specialist=[x[0] for x in specialist],
            frame_assets=frame_assets,native_faces=[x[0] for x in faces],backfills=backfills)

# Independently read the Immich stores for only the original and indexed keyframe IDs.
for asset,item in output.items():
    if not item:
        continue
    ids=','.join("'"+str(UUID(a))+"'" for a in dict.fromkeys([asset]+[f[0] for f in item['frame_assets']]))
    sql=f"""BEGIN READ ONLY;
    SET LOCAL statement_timeout='12s';
    WITH eligible AS (SELECT a.id,a."ownerId" FROM asset a JOIN asset v ON v.id='{asset}'
       AND a."ownerId"=v."ownerId" WHERE a.id IN ({ids}) AND a."deletedAt" IS NULL)
    SELECT jsonb_build_object(
       'assets',coalesce((SELECT jsonb_agg(id) FROM eligible),'[]'::jsonb),
       'location',(SELECT jsonb_build_object('latitude',latitude,'longitude',longitude,
         'place',jsonb_build_object('city',city,'state',state,'country',country))
         FROM asset_exif WHERE "assetId"='{asset}'),
       'metadata',coalesce((SELECT jsonb_agg(jsonb_build_array(a.id,to_jsonb(e)))
         FROM eligible a LEFT JOIN asset_exif e ON e."assetId"=a.id),'[]'::jsonb),
       'tags',coalesce((SELECT jsonb_agg(jsonb_build_array(a.id,to_jsonb(t)))
         FROM eligible a JOIN tag_asset x ON x."assetId"=a.id
         JOIN tag t ON t.id=x."tagId" AND t."userId"=a."ownerId"),'[]'::jsonb),
       'ocr',coalesce((SELECT jsonb_agg(jsonb_build_array(o."assetId",o.id,o.text,
         ARRAY[o.x1,o.y1,o.x2,o.y2,o.x3,o.y3,o.x4,o.y4]))
         FROM asset_ocr o JOIN eligible a ON a.id=o."assetId"
         WHERE o."isVisible" AND btrim(o.text)<>''),'[]'::jsonb),
       'faces',coalesce((SELECT jsonb_agg(jsonb_build_array(a.id,f.id,f."personGroupId",nullif(btrim(p.name),''),
         ARRAY[f."boundingBoxX1",f."boundingBoxY1",f."boundingBoxX2",f."boundingBoxY2"],
         ARRAY[f."imageWidth",f."imageHeight"]))
         FROM asset_face f JOIN eligible a ON a.id=f."assetId" AND f."ownerId"=a."ownerId"
         LEFT JOIN person p ON p."personGroupId"=f."personGroupId" AND p."ownerId"=a."ownerId" AND NOT p."isHidden"
         WHERE f."deletedAt" IS NULL AND f."isVisible"
         AND (f."personGroupId" IS NULL OR p."personGroupId" IS NOT NULL)),'[]'::jsonb));
    ROLLBACK;"""
    kubectl=['/var/lib/household-video/kubectl','--kubeconfig','/var/lib/household-video/kubeconfig',
             '--request-timeout=16s','-n','immich-pilot','exec','-i','deploy/immich-postgres','--',
             'psql','-XqAt','-v','ON_ERROR_STOP=1','-U','immich','-d','immich']
    item['immich']=json.loads(subprocess.check_output(kubectl,input=sql,text=True,timeout=20))
    raw=item['immich']['location'] or {}
    lat,lon=raw.get('latitude'),raw.get('longitude')
    item['wikimedia']=None
    item['wikimedia_epoch']=None
    if (type(lat) in (int,float) and type(lon) in (int,float)
            and -90<=lat<=90 and -180<=lon<=180 and (lat,lon)!=(0,0)):
        key=hashlib.sha256(json.dumps(['wikimedia-nearby-v1',round(float(lat),3),round(float(lon),3),1500]).encode()).hexdigest()
        with psycopg.connect(service='photo_pipeline',connect_timeout=10) as db:
            db.execute('SET TRANSACTION READ ONLY')
            db.execute("SET LOCAL statement_timeout='5s'")
            if db.execute("SELECT to_regclass('public.photo_place_cache')").fetchone()[0]:
                cached=db.execute('SELECT context,retrieved_at::text,extract(epoch from retrieved_at)::double precision FROM photo_place_cache WHERE key=%s',(key,)).fetchone()
                if cached:
                    item['wikimedia']={'cache_key':key,'context':cached[0],'retrieved_at':cached[1]}
                    item['wikimedia_epoch']=cached[2]
print(json.dumps(output,ensure_ascii=False))
'''


def canonical(rows):
    return sorted(json.dumps(row,sort_keys=True,ensure_ascii=False) for row in rows)


def indexing_misses(truth):
    """Report a lookup-time recovery separately from indexing-time evidence."""
    cached = truth['wikimedia']
    if not cached or not truth['wikimedia_epoch'] or truth['wikimedia_epoch'] > truth['published']:
        return []
    inputs = [truth['value'].get('shared',{}).get('context',{}),
              *(value for kind,value in truth['context'] if kind=='existing_context')]
    if truth['packet']:
        inputs.append(truth['packet']['value'].get('context',{}))
    linked = any(record.get('cache_key')==cached['cache_key']
                 and record.get('nearby_candidates')==cached['context'].get('candidates',[])
                 for source in inputs if isinstance(source,dict)
                 for record in source.get('saved_gps_enrichment',[]))
    return [] if linked else ['wikimedia_context_not_passed_to_indexer']


def examine(got, truth, expect):
    """Return failed checks by name, without printing private record contents."""
    failures = []

    def check(ok, name):
        if not ok:
            failures.append(name)

    check((got.get('run'),got.get('version_id'),got.get('source_sha256'),got.get('binding_digest'),
           got.get('summary_receipt_sha256')) ==
          tuple(truth[k] for k in ('run','version','source','binding','sha')), 'current_publication')
    check(got.get('saved_result') == truth['value'] and
          got.get('original_summary') == truth['value']['scope'], 'whole_video_result')
    check(canonical([[c.get(k) for k in ('run','window','receipt_sha256','scope','native_face_links',
                                        'review_annotations')] for c in got.get('clips',[])])
          == canonical(truth['clips']), 'exact_clips')
    for field in ('frames','observations'):
        key = 'native_'+field
        check(key in got and canonical(got[key]) == canonical(truth[field]), key)
    check('native_face_links' in got and canonical(got['native_face_links']) == canonical(truth['native_faces']),
          'saved_native_faces')
    check('linked_keyframes' in got and
          canonical([[f.get(k) for k in ('asset','sample_id','source_record','time')]
                     for f in got['linked_keyframes']]) == canonical(truth['frame_assets']),
          'source_bound_keyframes')
    check('native_action_results' in got and
          canonical(got['native_action_results']) == canonical(truth['actions']), 'native_actions')
    check('current_specialist_enrichment' in got and
          canonical(got['current_specialist_enrichment']) == canonical(truth['specialist']), 'specialist')
    stored = {}
    for kind,value in truth['context']:
        if kind not in ('video_summary_context_v1','video_summary_recorded_context_v1'):
            stored.setdefault(kind,[]).append(value)
    actual = got.get('saved_context',{})
    check({k:canonical(v) for k,v in actual.items()} == {k:canonical(v) for k,v in stored.items()},'linked_context')
    packet = got.get('saved_preparation',{})
    if truth['packet']:
        expected = truth['packet']['value']
        check(packet.get('status') == 'verified' and packet.get('sha256') == truth['packet']['sha256']
              and all(packet.get(k) == expected.get(k) for k in ('panels','scopes','track_map','tracking',
                                                                  'coverage','audio_segments')), 'preparation_packet')
    else:
        expected = {}
        check(packet.get('status') in ('no_registered_preparation','saved_packet_unavailable'),
              'preparation_availability')
    transcripts = [seg for group in stored.get('transcript_segments',[]) for seg in group]
    transcripts.extend(expected.get('audio_segments',[]))
    check('transcript_segments' in got and set(canonical(got['transcript_segments']))==set(canonical(transcripts)),
          'transcript')
    authority = truth['immich']
    context = got.get('immich_saved_context',{})
    records = context.get('records',[])
    check(context.get('status') == 'available' and sorted(r['asset'] for r in records)==sorted(authority['assets']),
          'immich_asset_coverage')
    check(canonical([[r['asset'],k['id'],k['text'],k['polygon']] for r in records for k in r['ocr']])
          == canonical(authority['ocr']), 'ocr')
    check(canonical([[r['asset'],r.get('capture_metadata')] for r in records])
          == canonical(authority['metadata']), 'immich_capture_metadata')
    check(canonical([[r['asset'],tag] for r in records for tag in r.get('tags',[])])
          == canonical(authority['tags']) and all('tags' in r for r in records), 'immich_tags')
    check(canonical([[r['asset'],*[f[k] for k in ('face_id','person_id','name','box','image_size')]]
                     for r in records for f in r['faces']]) == canonical(authority['faces']), 'immich_faces')
    names = got.get('people',{}).get('named_people',[])
    check({(p['person_id'],p['name']) for p in names} ==
          {(f[2],f[3]) for f in authority['faces'] if f[3]}, 'confirmed_people')
    place = authority['location'] or {}
    if any((place.get('place') or {}).values()) or all(place.get(k) is not None for k in ('latitude','longitude')):
        loc = got.get('recorded_location') or {}
        check(loc.get('asset') == got.get('asset') and all(loc.get(k)==place.get(k)
              for k in ('latitude','longitude','place')), 'recorded_location')
    else:
        check(not got.get('recorded_location') and got.get('location_status')=='no_recorded_location',
              'location_availability')
    flags={'location':got.get('recorded_location'),'transcript':got.get('transcript_segments'),
           'ocr':authority['ocr'],'named_people':names,'native_actions':got.get('native_action_results'),
           'specialist':got.get('current_specialist_enrichment'),'wikimedia':truth['wikimedia']}
    for k in expect.get('present',[]):
        check(bool(flags[k]),'required_present:'+k)
    for k in expect.get('absent',[]):
        check(not flags[k],'required_absent:'+k)
    profiles = [p['profile'] for p in got.get('completed_publications',[])]
    for prefix in expect.get('profiles',[]):
        check(any(p.startswith(prefix) for p in profiles),'publication_profile:'+prefix)
    actual_backfills = {b['run']:b for b in got.get('backfill_enrichments',[])}
    check('backfill_enrichments' in got and set(actual_backfills)=={b[1] for b in truth['backfills']},
          'backfill_membership')
    for profile,run,receipt,value,refs in truth['backfills']:
        current = actual_backfills.get(run,{})
        check((current.get('profile'),current.get('receipt_sha256'),current.get('result'))==(profile,receipt,value)
              and canonical(current.get('context',[]))==canonical(refs),'backfill_records')
    gps = got.get('gps_enrichment',{})
    check('wikimedia_nearby' in gps and gps['wikimedia_nearby'] == truth['wikimedia'], 'wikimedia_cache_entry')
    merged = got.get('consolidated_summary',{})
    check(merged.get('location',{}).get('record') == got.get('recorded_location')
          and merged.get('location',{}).get('status') == got.get('location_status'),
          'consolidated_location')
    check({(p['person_id'],p['name']) for p in merged.get('faces',{}).get('named_people',[])}
          == {(p['person_id'],p['name']) for p in names}
          and merged.get('faces',{}).get('status') in ('available','no_saved_faces','read_unavailable'),
          'consolidated_faces')
    action = merged.get('actions',{})
    check(action.get('native_results') == len(truth['actions'])
          and action.get('specialist_results') == len(truth['specialist'])
          and action.get('activity_candidates') == len(got.get('activity_candidates',[])),
          'consolidated_actions')
    tracking = merged.get('pose_tracking',{})
    check(tracking.get('native_frames') == len(truth['frames'])
          and tracking.get('native_observations') == len(truth['observations'])
          and tracking.get('tracking') == expected.get('tracking')
          and tracking.get('tracks') == expected.get('track_map',{}),
          'consolidated_pose_tracking')
    return failures


def write_misses(path, assets, authority, results):
    """Preserve measured misses by asset and publication without exporting evidence."""
    rows = []
    for asset, result in zip(assets, results, strict=True):
        truth = authority[asset]
        upstream = result.get('upstream_misses', [])
        failures = result['failures']
        if truth is None or upstream or failures:
            rows.append({
                'asset': asset,
                'publication': ({key: truth[key] for key in ('run', 'source', 'binding')}
                                if truth is not None else None),
                'missing_current_publication': truth is None,
                'upstream_misses': upstream,
                'reader_failures': failures,
            })
    document = {'scope': 'acceptance_cases', 'cases_checked': len(results), 'misses': rows}
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'w') as output:
        json.dump(document, output, indent=2)
        output.write('\n')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cases',required=True,type=Path)
    parser.add_argument('--command',type=Path,default=HERE/'video-summary')
    parser.add_argument('--misses',type=Path,
                        help='Write a new private report of measured misses keyed by asset UUID')
    args=parser.parse_args()
    cases=json.loads(args.cases.read_bytes())
    if not cases:
        parser.error('at least one private case is required')
    assets=[str(UUID(c['asset'])) for c in cases]
    phase='authority'
    try:
        # One bounded authority read per asset fits the existing host transport timeout.
        authority={}
        for index,asset in enumerate(assets,1):
            phase=f'authority case {index}'
            authority.update(remote('pumped-piglet',PROBE,{'assets':[asset]}))

        def lookup(*arguments):
            return json.loads(subprocess.check_output([str(args.command.resolve()),*arguments,'--json'],
                                                        text=True,stderr=subprocess.PIPE,timeout=90))

        phase='unknown asset'
        rejected=lookup('00000000-0000-0000-0000-000000000000')!=[]
        results=[]
        for index,(case,asset) in enumerate(zip(cases,assets),1):
            phase=f'lookup case {index}'
            found = [r for r in lookup(case['filename']) if r['asset']==asset]
            exact = lookup(asset)
            if len(found)!=1 or len(exact)!=1 or authority[asset] is None:
                result = {'case':index,'failures':['expected_source_current_result_missing']}
                if authority[asset] is not None:
                    result['upstream_misses'] = indexing_misses(authority[asset])
                results.append(result)
                continue
            failures=examine(exact[0],authority[asset],case.get('expect',{}))
            if found[0]!=exact[0]:
                failures.append('filename_uuid_equivalence')
            phase=f'catalog case {index}'
            catalog={r['asset']:r for r in lookup('list','--match',case['filename'])}
            profiles=catalog.get(asset,{}).get('profiles',[])
            if asset not in catalog or any(not any(p.startswith(prefix) for p in profiles)
                                           for prefix in case.get('expect',{}).get('profiles',[])):
                failures.append('completed_catalog')
            results.append({'case':index,'failures':failures,'upstream_misses':indexing_misses(authority[asset]),
                            'wikimedia_saved_cache_hit':authority[asset]['wikimedia'] is not None})
        if args.misses:
            phase='write misses'
            write_misses(args.misses, assets, authority, results)
    except (OSError,KeyError,ValueError,subprocess.SubprocessError) as error:
        stderr=getattr(error,'stderr','') or ''
        codes=re.findall(r'(?:psycopg\.errors\.)([A-Z][A-Za-z]+):',stderr)
        print(json.dumps({'passed':False,'phase':phase,'harness_error':type(error).__name__,
                          'authority_error':codes[-1] if codes else None}),file=sys.stderr)
        return 2
    success=not rejected and all(not r['failures'] for r in results)
    print(json.dumps({'passed':success,'indexing_passed':all('upstream_misses' in r and not r['upstream_misses'] for r in results),
                      'unknown_asset_passed':not rejected,'cases':results},indent=2))
    return 0 if success else 1


if __name__ == '__main__':
    raise SystemExit(main())
