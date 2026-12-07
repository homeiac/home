"""One database join for a saved video summary and its source-current context."""

import hashlib
import json
from pathlib import Path
from uuid import UUID

from .context import claims, place_label
from .identity_narrative import resolve_scope
from . import receipts


def unique(rows: list) -> list:
    """Deduplicate overlapping saved evidence while retaining its original order."""
    return list({json.dumps(row,sort_keys=True):row for row in rows}.values())


def catalog(db, schema: str, job: str, match: str | None) -> list[dict]:
    """List source-current whole-video publications, grouped by exact asset."""
    rows = db.execute(f"""
        WITH available AS MATERIALIZED (
            SELECT s.asset,s.profile,s.source_sha256,s.binding_digest,
                   regexp_replace(s.source_version::jsonb->>0,'^.*/','') AS filename
            FROM {schema}.rough_campaign_sources s
            JOIN household_video_index.partition_data n
              ON n.asset=s.asset AND n.source_version=s.source_sha256
            JOIN household_video_index.provenance_data b
              ON b.asset=s.asset AND b.binding_digest=s.binding_digest
            WHERE strpos(lower(regexp_replace(s.source_version::jsonb->>0,'^.*/','')),lower(%s))>0
        ), published AS MATERIALIZED (
            SELECT k.run,k.video_id,v.source_sha256,v.binding_digest
            FROM {schema}.enrichment_result_keys k
            JOIN {schema}.video_versions v USING(video_id,version_id)
            WHERE k.model='linked_generic_v1' AND k.scope_kind='video' AND k.window_id='video'
        ), candidates AS (
            SELECT s.asset,s.profile,t.updated,s.filename
            FROM available s JOIN {schema}.rough_tasks t USING(profile,asset)
            JOIN published p ON p.run='general-'||t.id
              AND (p.video_id,p.source_sha256,p.binding_digest)=(s.asset,s.source_sha256,s.binding_digest)
            WHERE t.status='complete' AND (t.kind='general_video' OR
                (t.kind='general_backfill' AND t.profile LIKE 'general-identity-backfill-%%'))
        ), grouped AS (
            SELECT asset, max(filename) filename, max(updated) saved_at,
                array_agg(DISTINCT profile ORDER BY profile) AS profiles,
                bool_or(profile='general-daft-library-v1') library,
                bool_or(profile LIKE 'general-gps-backfill-%%') location_backfill,
                bool_or(profile LIKE 'general-identity-backfill-%%') identity_backfill
            FROM candidates GROUP BY asset
        )
        SELECT asset,filename,saved_at,profiles,library,location_backfill,identity_backfill FROM grouped
        WHERE (%s='all' OR (%s='library' AND library)
              OR (%s='backfill' AND (location_backfill OR identity_backfill)))
        ORDER BY saved_at DESC,asset
    """,(match or '',job,job,job)).fetchall()
    return [dict(asset=asset,filename=name,saved_at=when,profiles=profiles,library=library,
                 gps_face_backfill=location,identity_backfill=identity,
                 immich_url='https://immich.app.home.panderosystems.com/photos/'+asset)
            for asset,name,when,profiles,library,location,identity in rows]


def saved_packet(spec: dict | None, identity: dict) -> dict:
    """Recover every saved witness/pose in the exact registered preparation packet."""
    if not spec:
        return {'status':'no_registered_preparation'}
    path = Path(spec['path'])
    if not path.is_absolute() or not path.is_relative_to('/var/lib/household-video/coordinator-v1'):
        return {'status':'unrecognized_saved_path'}
    try:
        raw = receipts.preparation_bytes(str(path), spec["sha256"]) if receipts.enabled() else path.read_bytes()
        packet = json.loads(raw)
        actual = hashlib.sha256(raw).hexdigest()
    except (OSError, ValueError, TypeError):
        return {'status':'saved_packet_unavailable'}
    if actual != spec['sha256'] or any(packet.get(k) != v for k,v in identity.items()):
        return {'status':'saved_packet_binding_mismatch'}
    fields = ('panels','scopes','track_map','tracking','face_links','face_link_policy',
              'coverage','reuse','previous_ingest','native_input_sha256',
              'specialist_enrichment','context','audio_segments')
    return {'status':'verified','sha256':actual,**{k:packet[k] for k in fields if k in packet}}


def by_video(db, schema: str, filename_or_asset: str) -> list[dict]:
    """Return all matching saved video summaries and their typed linked evidence."""
    SCHEMA = schema
    try:
        asset = str(UUID(filename_or_asset))
    except ValueError:
        asset = None
    match = 's.asset=%s' if asset else "lower(regexp_replace(s.source_version::jsonb->>0,'^.*/',''))=lower(%s)"
    rows = db.execute(f"""
     WITH selected AS MATERIALIZED (
      SELECT DISTINCT ON (s.asset) s.asset,s.source_version,s.source_sha256,s.binding_digest,
             n.samples,n.supported,n.occurrences
      FROM {SCHEMA}.rough_campaign_sources s
      JOIN household_video_index.partition_data n ON n.asset=s.asset AND n.source_version=s.source_sha256
      JOIN household_video_index.provenance_data b ON b.asset=s.asset AND b.binding_digest=s.binding_digest
      WHERE {match}
      ORDER BY s.asset,(s.profile='general-daft-library-v1') DESC,s.source_version
     )
     SELECT src.asset,src.source_version,k.committed_at,k.run,r.result,
            extra.reference,coalesce(clips.value,'[]'::jsonb),coalesce(links.value,'{{}}'::jsonb),
            src.samples,src.supported,src.occurrences,coalesce(faces.value,'[]'::jsonb),
            prior_location.reference,recorded.reference,coalesce(backfills.value,'[]'::jsonb),
            c_names.reference,prep.value,coalesce(frame_assets.value,'[]'::jsonb),
            coalesce(publications.value,'[]'::jsonb),k.version_id,r.receipt_sha256,
            src.source_sha256,src.binding_digest,specific.result,
            coalesce(native_actions.value,'[]'::jsonb),coalesce(specialist.value,'[]'::jsonb),
            coalesce(native_frames.value,'[]'::jsonb),coalesce(native_observations.value,'[]'::jsonb),
            coalesce(backfill_records.value,'[]'::jsonb)
     FROM selected src
     JOIN LATERAL (
      SELECT k.*,e.committed_at FROM {SCHEMA}.video_versions v
      JOIN {SCHEMA}.enrichment_result_keys k USING(video_id,version_id)
      JOIN {SCHEMA}.enrichment_runs e USING(run,video_id,version_id)
      WHERE v.video_id=src.asset AND v.source_sha256=src.source_sha256 AND v.binding_digest=src.binding_digest
        AND k.model='linked_generic_v1' AND k.scope_kind='video'
      ORDER BY e.committed_at DESC,k.run DESC LIMIT 1
     ) k ON true
     JOIN {SCHEMA}.model_results r ON (r.run,r.model,r.window_id)=(k.run,k.model,k.window_id)
     LEFT JOIN LATERAL (
      SELECT c.reference FROM {SCHEMA}.result_context l
      JOIN {SCHEMA}.context_references c USING(context_id,video_id,version_id)
      WHERE (l.run,l.model,l.window_id,l.video_id,l.version_id)=(k.run,k.model,k.window_id,k.video_id,k.version_id)
       AND c.kind='video_summary_context_v1' AND c.reference->>'original_summary_sha256'=r.receipt_sha256
      ORDER BY c.context_id DESC LIMIT 1
     ) extra ON true
     LEFT JOIN LATERAL (
      SELECT c.reference FROM {SCHEMA}.result_context l
      JOIN {SCHEMA}.context_references c USING(context_id,video_id,version_id)
      JOIN {SCHEMA}.model_results original ON (original.run,original.model,original.window_id)=(l.run,l.model,l.window_id)
      JOIN {SCHEMA}.enrichment_runs e ON (e.run,e.video_id,e.version_id)=(l.run,l.video_id,l.version_id)
      WHERE (l.video_id,l.version_id,l.model,l.window_id)=(k.video_id,k.version_id,k.model,k.window_id)
        AND c.kind='video_summary_recorded_context_v1'
        AND c.reference->>'original_summary_sha256'=original.receipt_sha256
      ORDER BY (c.reference->>'location_status'='available') DESC,e.committed_at DESC,c.context_id DESC LIMIT 1
     ) recorded ON true
     LEFT JOIN LATERAL (
      SELECT c.reference FROM {SCHEMA}.result_context l
      JOIN {SCHEMA}.context_references c USING(context_id,video_id,version_id)
      JOIN {SCHEMA}.model_results original ON (original.run,original.model,original.window_id)=(l.run,l.model,l.window_id)
      JOIN {SCHEMA}.enrichment_runs e ON (e.run,e.video_id,e.version_id)=(l.run,l.video_id,l.version_id)
      WHERE (l.video_id,l.version_id,l.model,l.window_id)=(k.video_id,k.version_id,k.model,k.window_id)
        AND c.kind='video_summary_named_people_v1'
        AND c.reference->>'original_summary_sha256'=original.receipt_sha256
      ORDER BY e.committed_at DESC,c.context_id DESC LIMIT 1
     ) c_names ON true
     LEFT JOIN LATERAL (
      SELECT location AS reference
      FROM jsonb_array_elements(coalesce(r.result#>'{{shared,context,saved_locations}}','[]'::jsonb)) location
      WHERE location->>'asset'=src.asset AND location->>'source'='immich_original_asset_metadata'
        AND location->>'binding'='verified_immich_asset_id'
      LIMIT 1
     ) prior_location ON true
     LEFT JOIN LATERAL (
      SELECT jsonb_agg(jsonb_build_object('run',k2.run,'window',k2.window_id,'scope',r2.result->'scope',
               'native_face_links',r2.result->'shared'->'native_face_links',
               'review_annotations',r2.result->'review_annotations','receipt_sha256',r2.receipt_sha256)
          ORDER BY (r2.result->'scope'->>'start')::numeric,k2.window_id) value
      FROM (
        SELECT DISTINCT ON (child.window_id) child.run,child.model,child.window_id
        FROM {SCHEMA}.result_dependencies d
        JOIN {SCHEMA}.enrichment_result_keys child ON (child.run,child.model,child.window_id,child.video_id,child.version_id)=
            (d.parent_run,d.parent_model,d.parent_window,d.video_id,d.version_id)
        WHERE (d.run,d.model,d.window_id,d.video_id,d.version_id)=(k.run,k.model,k.window_id,k.video_id,k.version_id)
          AND child.model='linked_generic_v1' AND child.scope_kind='chunk'
        ORDER BY child.window_id,(child.run=k.run) DESC,child.run DESC
      ) k2
      JOIN {SCHEMA}.model_results r2 ON (r2.run,r2.model,r2.window_id)=(k2.run,k2.model,k2.window_id)
     ) clips ON true
     LEFT JOIN LATERAL (
      SELECT jsonb_object_agg(kind,items) value FROM (
       SELECT c.kind,jsonb_agg(c.reference ORDER BY c.context_id) items
       FROM {SCHEMA}.result_context l
       JOIN {SCHEMA}.context_references c USING(context_id,video_id,version_id)
       WHERE (l.run,l.model,l.window_id,l.video_id,l.version_id)=(k.run,k.model,k.window_id,k.video_id,k.version_id)
          AND c.kind NOT IN ('video_summary_context_v1','video_summary_recorded_context_v1')
       GROUP BY c.kind
      ) by_kind
     ) links ON true
     LEFT JOIN LATERAL (
      SELECT jsonb_agg(to_jsonb(f) || jsonb_build_object(
                'person_id',f.evidence->'person_id','current_identity',to_jsonb(i))
                ORDER BY f.face_id) value
      FROM household_video_native_faces f
      LEFT JOIN household_video_native_face_identity_current i
        ON (i.asset,i.source_version,i.face_id,i.frame_asset)=(f.asset,f.source_version,f.face_id,f.frame_asset)
      WHERE f.asset=src.asset AND f.source_version=src.source_version
        AND f.evidence->>'source_sha256'=src.source_sha256
     ) faces ON true
     LEFT JOIN LATERAL (
      SELECT jsonb_agg(jsonb_build_object('profile',t.profile,'run',k2.run,'saved_at',t.updated)
                      ORDER BY t.updated DESC) value
      FROM {SCHEMA}.rough_tasks t
      JOIN {SCHEMA}.enrichment_result_keys k2 ON k2.run='general-'||t.id
          AND k2.video_id=src.asset AND k2.version_id=k.version_id
          AND k2.model='linked_generic_v1' AND k2.scope_kind='video'
      WHERE t.asset=src.asset AND t.kind='general_video' AND t.status='complete'
        AND t.profile LIKE 'general-gps-backfill-%%' AND t.payload->>'source_sha256'=src.source_sha256
        AND t.payload->>'binding_digest'=src.binding_digest
     ) backfills ON true
     LEFT JOIN LATERAL (
      WITH RECURSIVE lineage(run,depth) AS (
        SELECT k.run,0 UNION ALL
        SELECT d.parent_run,l.depth+1 FROM lineage l
        JOIN {SCHEMA}.result_dependencies d ON d.run=l.run AND d.model='linked_generic_v1' AND d.window_id='video'
          AND d.parent_model='linked_generic_v1' AND d.parent_window='video'
          AND d.video_id=k.video_id AND d.version_id=k.version_id
        WHERE l.depth<8
      )
      SELECT jsonb_build_object('path',t.payload->>'parent','sha256',t.payload->>'input_digest') value
      FROM lineage
      JOIN {SCHEMA}.rough_tasks current_task ON current_task.id=substring(lineage.run FROM 9)
        AND current_task.kind='general_video'
      JOIN {SCHEMA}.rough_tasks t ON t.asset=src.asset AND t.profile=current_task.profile
        AND t.kind='general_prepare' AND t.status='complete'
        AND t.payload->>'parent'=current_task.payload->>'parent'
        AND t.payload->>'source_sha256'=src.source_sha256 AND t.payload->>'binding_digest'=src.binding_digest
      ORDER BY lineage.depth,t.updated DESC LIMIT 1
     ) prep ON true
     LEFT JOIN LATERAL (
      SELECT jsonb_agg(jsonb_build_object('asset',f.frame_asset,'sample_id',f.sample_id,
               'time',coalesce(f.evidence->'time',f.evidence#>'{{sample,time}}'),
               'source_record',to_jsonb(f)) ORDER BY f.sample_id) value
      FROM household_video_native_face_frames f
      WHERE f.asset=src.asset AND f.source_version=src.source_version
        AND f.evidence->>'source_sha256'=src.source_sha256
        AND f.evidence->>'binding_digest'=src.binding_digest
     ) frame_assets ON true
     LEFT JOIN LATERAL (
      SELECT jsonb_agg(jsonb_build_object('profile',t.profile,'run',k2.run,'saved_at',t.updated)
                      ORDER BY t.updated DESC) value
      FROM {SCHEMA}.rough_tasks t
      JOIN {SCHEMA}.enrichment_result_keys k2 ON k2.run='general-'||t.id
          AND k2.video_id=src.asset AND k2.version_id=k.version_id
          AND k2.model='linked_generic_v1' AND k2.scope_kind='video'
      WHERE t.asset=src.asset AND t.status='complete' AND
        (t.kind='general_video' OR (t.kind='general_backfill' AND t.profile LIKE 'general-identity-backfill-%%'))
     ) publications ON true
     LEFT JOIN {SCHEMA}.model_results specific ON specific.run=k.run AND specific.window_id=k.window_id
         AND specific.model='linked_specific_decision_v1'
     LEFT JOIN LATERAL (
      SELECT jsonb_agg(to_jsonb(a)) value FROM household_video_current_actions a
      WHERE a.asset=src.asset AND a.source_version=src.source_version
        AND a.source_sha256=src.source_sha256 AND a.binding_digest=src.binding_digest
     ) native_actions ON true
     LEFT JOIN LATERAL (
      SELECT jsonb_agg(to_jsonb(a)) value FROM {SCHEMA}.current_rough_visibility a
      WHERE a.asset=src.asset AND a.source_sha256=src.source_sha256 AND a.binding_digest=src.binding_digest
     ) specialist ON true
     LEFT JOIN LATERAL (
      SELECT jsonb_agg(to_jsonb(f) ORDER BY f.pts,f.sample) value
      FROM household_video_index.frames f WHERE f.asset=src.asset
     ) native_frames ON true
     LEFT JOIN LATERAL (
      SELECT jsonb_agg(to_jsonb(o) ORDER BY o.pts,o.sample,o.occurrence) value
      FROM household_video_index.observations o WHERE o.asset=src.asset
     ) native_observations ON true
     LEFT JOIN LATERAL (
      SELECT jsonb_agg(jsonb_build_object('profile',t.profile,'run',k2.run,
             'receipt_sha256',r2.receipt_sha256,'result',r2.result,
             'context',coalesce(context.value,'[]'::jsonb)) ORDER BY t.updated DESC) value
      FROM {SCHEMA}.rough_tasks t
      JOIN {SCHEMA}.enrichment_result_keys k2 ON k2.run='general-'||t.id
          AND k2.video_id=k.video_id AND k2.version_id=k.version_id
          AND k2.model='linked_generic_v1' AND k2.window_id='video'
      JOIN {SCHEMA}.model_results r2 ON (r2.run,r2.model,r2.window_id)=(k2.run,k2.model,k2.window_id)
      LEFT JOIN LATERAL (
       SELECT jsonb_agg(jsonb_build_array(c.kind,c.reference)) value
       FROM {SCHEMA}.result_context l
       JOIN {SCHEMA}.context_references c USING(context_id,video_id,version_id)
       WHERE (l.run,l.model,l.window_id,l.video_id,l.version_id)=
             (k2.run,k2.model,k2.window_id,k2.video_id,k2.version_id)
      ) context ON true
      WHERE t.asset=src.asset AND t.status='complete'
        AND (t.kind='general_backfill' OR t.profile LIKE '%%backfill-%%')
     ) backfill_records ON true
     ORDER BY k.committed_at DESC,src.asset
     """,(asset or filename_or_asset,)).fetchall()

    result = []
    for row in rows:
        (asset, source, updated, run, original, attached, clips, context,
         samples, supported, occurrences, faces, prior_location, metadata, backfills,
         names_snapshot, preparation, frame_assets, publications, version_id, receipt_sha256,
         source_sha256, binding_digest, specific, native_actions, specialist,
         native_frames, native_observations, backfill_records) = row
        scope = original['scope']
        packet = saved_packet(preparation,dict(asset=asset,source_version=source,
                              source_sha256=source_sha256,binding_digest=binding_digest))
        enrichment = attached or scope.get('summary_context') or {}
        recorded = (metadata or {}).get('recorded_location') or enrichment.get('recorded_location') or prior_location
        label = place_label(recorded)
        description = scope['description']['value']
        identities = {}
        for snapshot in [names_snapshot] if names_snapshot else []:
            for observation in snapshot['people']:
                key = observation['person_id']
                identities.setdefault(key,{'person_id':key,'name':observation['name'],
                                           'authority':'Immich','evidence':[]})['evidence'].append(observation)
        named_people = sorted(identities.values(),key=lambda item:item['name'].casefold())
        scopes = [scope,*(clip['scope'] for clip in clips)]
        actions = [claim for item in scopes for claim in claims(item,set(item['frame_indices']))]
        actors = [{'scope':item['id'],**actor} for item in scopes for actor in item.get('actors',[])]
        keypoints = {}
        actor_fields = ('activity','appearance','face_visibility')
        for actor in actors:
            for field in actor_fields:
                for evidence in actor.get(field,{}).get('evidence',[]):
                    pose = evidence.get('observation') or {}
                    if pose.get('xy') and pose.get('scores'):
                        keypoints[(pose['frame_index'],pose['id'],pose['track'])] = pose
        pose_coverage = {'retained_frames':samples,'supported_pose_observations':supported,
                         'observations':occurrences}
        pose_summary = enrichment.get('retained_source_pose_summary') or enrichment.get('pose_summary')
        if pose_summary is None:
            pose_summary = {'authority':'Saved summary claim evidence',
                            'frames_with_saved_keypoints':len({key[0] for key in keypoints}),
                            'saved_keypoint_observations':len(keypoints)}
        result.append({
            'asset': asset,
            'run': run,
            'filename': (metadata or {}).get('filename') or json.loads(source)[0].rsplit('/',1)[-1],
            'source_version': source,
            'source_sha256': source_sha256,
            'binding_digest': binding_digest,
            'version_id': str(version_id),
            'summary_receipt_sha256': receipt_sha256,
            'saved_at': updated,
            'immich_url': 'https://immich.app.home.panderosystems.com/photos/' + asset,
            'summary': None,
            'recorded_location': recorded,
            'location_status': 'available' if recorded else (metadata or {}).get('location_status','not_attached'),
            'completed_gps_backfills': backfills,
            'completed_publications': publications,
            'backfill_enrichments': backfill_records,
            'transcript_segments': unique([seg for group in context.get('transcript_segments',[]) for seg in group]
                                          + packet.get('audio_segments',[])),
            'people': {'named_people':named_people,
                       'native_face_links':faces,'scoped_actor_observations':actors},
            'poses': {'native_coverage':pose_coverage,
                      'saved_keypoint_observations_in_claim_evidence':list(keypoints.values()),
                      'summary':pose_summary},
            'specialist_enrichment':original.get('shared',{}).get('specialist_enrichment'),
            'current_specialist_enrichment':specialist,
            'native_action_results':native_actions,
            'native_frames':native_frames,
            'native_observations':native_observations,
            'pose_summary': pose_summary,
            'retained_packet_pose_coverage': original.get('shared', {}).get('reuse'),
            'native_pose_coverage': pose_coverage,
            'summary_witness_pose_coverage': enrichment.get('pose_summary'),
            'activity_candidates': unique(enrichment.get('activity_candidates',[]) + actions),
            'original_summary': scope,
            'saved_result': original,
            'specific_enrichment_decision': specific,
            'saved_preparation': packet,
            'linked_keyframes': frame_assets,
            'clips': clips,
            'saved_context': context,
            'native_face_links': faces,
        })
    return result


def supplied_context(item: dict) -> dict | None:
    """Expose source-bound user knowledge without turning it into model evidence."""
    value = item.get('saved_result', {}).get('shared', {}).get('context', {}).get('user_context')
    if (isinstance(value, dict) and value.get('asset') == item['asset']
            and value.get('source_sha256') == item['source_sha256']
            and value.get('provenance') == 'user_provided'
            and isinstance(value.get('statement'), str) and value['statement'].strip()):
        return value
    return None


def consolidate(results: list[dict]) -> None:
    """Present saved domains together with references to their full records."""
    for item in results:
        scope=item.get('saved_result',{}).get('scope',{})
        # Publication owns prose assembly. API evidence reads never call here.
        label=place_label(item.get('recorded_location'))
        names=', '.join(dict.fromkeys(p['name'] for p in item.get('people',{}).get('named_people',[])))
        description=scope.get('description',{}).get('value')
        if description:
            item['summary']=' '.join(part for part in (
                f'Recorded location (Immich): {label}.' if label else None,
                description if description!='unknown' else None,
                f'People linked in Immich: {names}.' if names else None) if part) or None
        resolved=resolve_scope(item,scope)
        item['identity_resolved']=resolved
        description=scope.get('description',{}).get('value')
        named=resolved.get('description',{}).get('value')
        if description and named and description!=named and item.get('summary'):
            item['summary']=item['summary'].replace(description,named,1)
        for clip in item.get('clips',[]):
            clip['identity_resolved']=resolve_scope(item,clip['scope'])
        interactions=resolved['hand_interactions']
        for event in interactions:
            annotation=event.get('summary')
            if (event.get('rubbing_label')=='likely_rubbing' and annotation
                    and annotation not in (item.get('summary') or '')):
                item['summary']=' '.join(filter(None,(item.get('summary'),annotation)))
        provided = supplied_context(item)
        item['user_context'] = provided
        if provided:
            # The narrative uses a short excerpt; the complete statement stays
            # available under user_context with its original provenance.
            excerpt = provided['statement'].split('. ', 1)[0].rstrip('.') + '.'
            annotation = 'User-provided context: ' + excerpt
            if not (item.get('summary') or '').endswith(annotation):
                item['summary'] = ' '.join(filter(None, (item.get('summary'), annotation)))
        people = item['people']['named_people']
        packet = item['saved_preparation']
        immich = item.get('immich_saved_context',{})
        faces = item['native_face_links'] or any(r['faces'] for r in immich.get('records',[]))
        action_count = len(item['activity_candidates'])
        native = len(item['native_action_results'])
        specialist = len(item['current_specialist_enrichment'])
        def action_present(claim: dict) -> bool:
            return bool(claim.get('value') not in (None,'','unknown') and not claim.get('binding_errors'))
        scene_action=resolved.get('activity',{})
        actor_actions=[{k:actor[k] for k in ('track','name','activity')}
                       for actor in resolved.get('actors',[]) if action_present(actor.get('activity',{}))]
        chunk_actions=[{'scope':clip['scope']['id'],'activity':clip['identity_resolved'].get('activity',{}),
                        'actors':[{k:actor[k] for k in ('track','name','activity')}
                                  for actor in clip['identity_resolved'].get('actors',[])
                                  if action_present(actor.get('activity',{}))]}
                       for clip in item.get('clips',[])]
        item['consolidated_summary'] = {
            'narrative':item['summary'],
            'user_context':provided,
            'location':{'record':item['recorded_location'],'status':item['location_status'],
                        'enrichment':item.get('gps_enrichment'),'evidence':'gps_enrichment'},
            'faces':{'status':'available' if faces or people else
                      'no_saved_faces' if immich.get('status')=='available' else 'read_unavailable',
                     'named_people':[{k:p[k] for k in ('person_id','name')} for p in people],
                     'evidence':['people','native_face_links','immich_saved_context']},
            'actions':{'status':'available' if action_count or native or specialist or action_present(scene_action) or actor_actions
                       or any(action_present(c['activity']) or c['actors'] for c in chunk_actions) else 'no_saved_actions',
                       'activity_candidates':action_count,'native_results':native,
                       'specialist_results':specialist,
                       'scene':scene_action,'actors':actor_actions,'chunks':chunk_actions,
                       'evidence':['activity_candidates','native_action_results','current_specialist_enrichment',
                                   'identity_resolved.activity','identity_resolved.actors','clips.identity_resolved']},
            'pose_tracking':{'status':packet['status'],'tracking':packet.get('tracking'),
                             'tracks':packet.get('track_map',{}),'native_frames':len(item['native_frames']),
                             'native_observations':len(item['native_observations']),
                             'evidence':['saved_preparation','native_frames','native_observations']},
        }
        item['statue_interaction_review']={
            'status':'reviewed' if 'hand_interactions' in item.get('saved_result',{}).get('scope',{}) else 'not_reviewed',
            'run':item.get('run'), 'events':interactions,
            'contact_candidates':[e for e in interactions if e.get('statue_contact_candidate') is True],
            'rubbing_events':[e for e in interactions if e.get('statue_rubbing_candidate') is True],
            'chunk_events':[{'scope':c['scope']['id'],'events':c['identity_resolved']['hand_interactions']}
                            for c in item.get('clips',[]) if 'hand_interactions' in c['scope']],
            'authority':'source-bound visual contact plus separately recorded motion evidence; not user-provided action labels',
            'confidence':'uncalibrated; chunk and whole views are not independent evidence'}
        item['consolidated_summary']['statue_interactions']=item['statue_interaction_review']
        segments=item.get('transcript_segments',[])
        jobs=item.get('saved_result',{}).get('shared',{}).get('context',{}).get('saved_audio',[])
        states={job.get('audio_state') for job in jobs}
        audio_status=('transcribed' if segments else 'uncertain_speech' if 'uncertain_speech' in states
                      else 'no_speech_detected' if states=={'no_speech'} else 'no_saved_transcript')
        item['consolidated_summary']['audio']={'status':audio_status,'segments':segments,'saved_jobs':jobs,
            'assessment':'Saved automatic speech recognition result; no_speech is not proof of silence.'}
