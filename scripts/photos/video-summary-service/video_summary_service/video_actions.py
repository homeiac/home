"""Query retained video face/action evidence, independently of the photo index.

Counts concern distinct source-current indexed videos. Face assignments are the
retained backfill checkpoint, not a fresh Immich recognition run. Current person
names are read separately; every action must still match all saved face witnesses.
"""
import json
import time

from .photo_actions import cursor_for, read_cursor
from .people_catalog import immich_reader
from .publications import COMPOSER_VERSION

PROFILE = 'saved-video-actions-v1'
FILTERS = {'view': ('matches', 'gaps'), 'coverage': ('any', 'all'),
           'gap': ('all', 'face_backfill_unknown', 'face_backfill_incomplete', 'no_retained_faces', 'unnamed_face',
                   'missing_individual_action', 'saved_summary_missing', 'saved_action_link_unresolved',
                   'missing_openlabel_mapping', 'query_index_pending'),
           'face_backfill': ('any', 'complete', 'incomplete', 'unknown')}


def options(value: dict) -> dict:
    """Admit only fixed read-only predicates; never silently omit a condition."""
    if not isinstance(value, dict) or set(value) != set(FILTERS):
        raise ValueError('invalid_video_action_options')
    if any(value[k] not in allowed for k, allowed in FILTERS.items()):
        raise ValueError('invalid_video_action_option')
    if value['view'] == 'matches' and value['gap'] != 'all':
        raise ValueError('gap_filter_requires_gaps_view')
    return value


SQL = r'''
WITH sources AS MATERIALIZED (
 SELECT DISTINCT ON(s.asset) s.asset,s.source_version,s.source_sha256,s.binding_digest
 FROM household_video_action_evaluation.rough_campaign_sources s
 JOIN household_video_index.partition_data n ON n.asset=s.asset AND n.source_version=s.source_sha256
 JOIN household_video_index.provenance_data b ON b.asset=s.asset AND b.binding_digest=s.binding_digest
 ORDER BY s.asset,(s.profile='general-daft-library-v1') DESC,s.source_version
), committed AS MATERIALIZED (
 SELECT DISTINCT ON(s.asset) s.*,k.run,r.receipt_sha256
 FROM sources s
 JOIN household_video_action_evaluation.video_versions v ON v.video_id=s.asset
  AND v.source_sha256=s.source_sha256 AND v.binding_digest=s.binding_digest
 JOIN household_video_action_evaluation.enrichment_result_keys k USING(video_id,version_id)
 JOIN household_video_action_evaluation.enrichment_runs e USING(run,video_id,version_id)
 JOIN household_video_action_evaluation.model_results r ON (r.run,r.model,r.window_id)=(k.run,k.model,k.window_id)
 JOIN household_video_action_evaluation.rough_tasks t ON 'general-'||t.id=k.run AND t.asset=s.asset
 WHERE k.model='linked_generic_v1' AND k.scope_kind='video' AND k.window_id='video'
  AND t.status='complete' AND (t.kind='general_video' OR
      (t.kind='general_backfill' AND t.profile LIKE 'general-identity-backfill-%%'))
 ORDER BY s.asset,e.committed_at DESC,k.run DESC
), publication_keys AS MATERIALIZED (
 SELECT DISTINCT ON(c.asset) c.asset,p.composer_version,p.input_sha256,p.published_at
 FROM committed c JOIN video_summary_publications.revisions p ON p.asset=c.asset
  AND p.source_sha256=c.source_sha256 AND p.binding_digest=c.binding_digest
  AND p.run=c.run AND p.summary_receipt_sha256=c.receipt_sha256
 WHERE p.composer_version=%(composer)s ORDER BY c.asset,p.published_at DESC,p.input_sha256
), publications AS MATERIALIZED (
 SELECT p.asset,f.actions AS actor_actions FROM publication_keys k JOIN video_summary_publications.revisions p
  USING(asset,composer_version,input_sha256) JOIN video_action_queries.publication_actions f
  ON (f.asset,f.composer_version,f.input_sha256,f.payload_sha256)=(p.asset,p.composer_version,p.input_sha256,p.payload_sha256)
), names AS MATERIALIZED (
 SELECT * FROM jsonb_to_recordset(%(names)s::jsonb) AS p(person_id text,name text)
), receipt_parts AS MATERIALIZED (
 SELECT r.asset,r.sample_id,r.frame_asset,r.observed,r.extent,r.frame_complete,
 (r.source_sha256=c.source_sha256 AND r.binding_digest=c.binding_digest
  AND r.record_sample=r.sample_id AND r.sample_source=c.source_sha256) IS TRUE AS source_bound,
 r.frame_digest,r.pts,r.time_base,r.origin_pts
 FROM committed c JOIN video_action_queries.frame_facts r ON r.asset=c.asset AND r.source_version=c.source_version
 JOIN household_video_native_face_frames native
 ON (native.asset,native.source_version,native.sample_id,native.receipt_sha256,native.observed)=
    (r.asset,r.source_version,r.sample_id,r.receipt_sha256,r.observed)
), retained AS MATERIALIZED (
 SELECT c.asset,f.sample,f.frame_digest,r.frame_asset,r.observed,r.extent,r.frame_complete,
 (header.sample_id IS NOT NULL AND r.sample_id IS NULL) AS index_pending,
 (r.source_bound AND r.frame_digest=f.frame_digest AND r.pts=f.pts::text
  AND r.time_base=f.time_base AND r.origin_pts=f.origin_pts::text) IS TRUE AS bound
 FROM committed c JOIN household_video_index.frames f ON f.asset=c.asset
 LEFT JOIN receipt_parts r ON r.asset=c.asset AND r.sample_id=f.sample
 LEFT JOIN household_video_native_face_frames header ON header.asset=c.asset AND header.source_version=c.source_version AND header.sample_id=f.sample
), processing AS MATERIALIZED (
 SELECT asset,count(*)::int AS retained_frames,
 count(*) FILTER(WHERE bound AND frame_complete)::int AS completed_frames,
 max(observed) AS observed,bool_or(index_pending) AS index_pending FROM retained GROUP BY asset
), face_index_status AS MATERIALIZED (
 SELECT c.asset,bool_or(f.face_id IS NULL) AS pending
 FROM committed c JOIN household_video_native_faces n ON n.asset=c.asset AND n.source_version=c.source_version
 LEFT JOIN video_action_queries.face_facts f ON
 (f.asset,f.source_version,f.face_id,f.frame_asset,f.receipt_sha256,f.observed)=
 (n.asset,n.source_version,n.face_id,n.frame_asset,n.receipt_sha256,n.observed)
 GROUP BY c.asset
), faces AS MATERIALIZED (
 SELECT f.asset,f.face_id::text AS face_id,f.frame_asset::text AS frame_asset,
  f.sample_id AS sample_id,f.frame_sha256 AS frame_sha256,
  CASE WHEN i.face_id IS NOT NULL THEN i.person_id::text ELSE f.person_id END AS person_id,
  n.name,f.box AS box,f.image_size AS image_size,
  greatest(f.observed,i.observed) AS observed
 FROM committed c JOIN video_action_queries.face_facts f ON f.asset=c.asset AND f.source_version=c.source_version
 JOIN household_video_native_faces native ON
 (native.asset,native.source_version,native.face_id,native.frame_asset,native.receipt_sha256,native.observed)=
 (f.asset,f.source_version,f.face_id,f.frame_asset,f.receipt_sha256,f.observed)
 JOIN retained r ON r.asset=f.asset AND r.sample=f.sample_id AND r.frame_asset=f.frame_asset
 LEFT JOIN household_video_native_face_identity_current i ON (i.asset,i.source_version,i.face_id,i.frame_asset)=(f.asset,f.source_version,f.face_id,f.frame_asset)
 LEFT JOIN names n ON n.person_id=CASE WHEN i.face_id IS NOT NULL THEN i.person_id::text ELSE f.person_id END
 WHERE r.bound AND f.source_sha256=c.source_sha256
 AND f.frame_sha256=r.frame_digest AND f.geometry_status='in_bounds'
 AND f.image_size=r.extent
), raw_actions AS MATERIALIZED (
 SELECT p.asset,a.ordinality AS action_id,a.value AS claim
 FROM publications p CROSS JOIN LATERAL jsonb_array_elements(
  CASE WHEN jsonb_typeof(p.actor_actions)='array'
  THEN p.actor_actions ELSE '[]'::jsonb END) WITH ORDINALITY a
), raw_witnesses AS MATERIALIZED (
 SELECT a.asset,a.action_id,a.claim->>'person_id' AS expected_person,a.claim->>'track' AS expected_track,link
 FROM raw_actions a CROSS JOIN LATERAL jsonb_array_elements(CASE WHEN jsonb_typeof(a.claim->'identity_evidence')='array' THEN a.claim->'identity_evidence' ELSE '[]'::jsonb END) link
 UNION ALL
 SELECT a.asset,a.action_id,a.claim#>>'{companion_identity,person_id}',link->>'track',link
 FROM raw_actions a CROSS JOIN LATERAL jsonb_array_elements(CASE WHEN jsonb_typeof(a.claim#>'{companion_identity,identity_evidence}')='array' THEN a.claim#>'{companion_identity,identity_evidence}' ELSE '[]'::jsonb END) link
), witnesses AS MATERIALIZED (
 SELECT a.asset,a.action_id,bool_and((f.face_id IS NOT NULL
   AND link->>'method'='source_current_keyframe_unique_body_containment'
   AND link->>'track'=a.expected_track) IS TRUE) AS valid
 FROM raw_witnesses a LEFT JOIN faces f ON f.asset=a.asset AND f.face_id=link->>'face_id'
  AND f.sample_id=link->>'sample_id' AND f.frame_sha256=link->>'frame_sha256'
  AND f.person_id=link->>'person_id' AND f.person_id=a.expected_person
 GROUP BY a.asset,a.action_id
), actions AS MATERIALIZED (
 SELECT a.*,n.name AS current_name,
 (nullif(btrim(a.claim->>'value'),'') IS NOT NULL AND n.name IS NOT NULL
  AND jsonb_typeof(a.claim->'identity_evidence')='array' AND a.claim->'identity_evidence'!='[]'::jsonb
  AND jsonb_typeof(a.claim->'evidence_frames')='array' AND a.claim->'evidence_frames'!='[]'::jsonb
  AND w.valid
  AND (NOT a.claim ? 'companion_identity' OR (jsonb_typeof(a.claim#>'{companion_identity,identity_evidence}')='array' AND a.claim#>'{companion_identity,identity_evidence}'!='[]'::jsonb))
  AND NOT EXISTS(
   SELECT 1 FROM jsonb_array_elements(CASE WHEN jsonb_typeof(a.claim->'evidence_frames')='array' THEN a.claim->'evidence_frames' ELSE '[]'::jsonb END) frame
   WHERE NOT EXISTS(SELECT 1 FROM jsonb_array_elements(CASE WHEN jsonb_typeof(a.claim->'identity_evidence')='array' THEN a.claim->'identity_evidence' ELSE '[]'::jsonb END) link WHERE link->'frame_index'=frame))
 ) IS TRUE AS explicit
 FROM raw_actions a LEFT JOIN names n ON n.person_id=a.claim->>'person_id'
 LEFT JOIN witnesses w ON (w.asset,w.action_id)=(a.asset,a.action_id)
), people_coverage AS MATERIALIZED (
 SELECT f.asset,count(*)::int AS face_count,count(*) FILTER(WHERE f.name IS NOT NULL)::int AS named_face_count,
 count(DISTINCT f.person_id) FILTER(WHERE f.name IS NOT NULL)::int AS named_people,
 count(DISTINCT f.person_id) FILTER(WHERE f.name IS NOT NULL AND a.linked)::int AS linked_people,
 max(f.observed) AS observed
 FROM faces f LEFT JOIN (SELECT asset,claim->>'person_id' AS person_id,bool_or(explicit) AS linked FROM actions GROUP BY asset,claim->>'person_id') a
 ON a.asset=f.asset AND a.person_id=f.person_id GROUP BY f.asset
) , action_gaps AS MATERIALIZED (
 SELECT asset,bool_or(NOT explicit) AS saved_action_link_unresolved,
 bool_or(explicit AND nullif(claim->>'openlabel_code','') IS NULL) AS missing_openlabel_mapping
 FROM actions GROUP BY asset
), coverage AS MATERIALIZED (
 SELECT c.asset,c.source_sha256,c.binding_digest,c.run,
 regexp_replace(c.source_version::jsonb->>0,'^.*/','') AS filename,
 coalesce(f.face_count,0) AS face_count,coalesce(f.named_face_count,0) AS named_face_count,
 coalesce(f.named_people,0) AS named_people,coalesce(f.linked_people,0) AS linked_people,
 coalesce(p.retained_frames,0) AS retained_frames,coalesce(p.completed_frames,0) AS completed_frames,
 CASE WHEN p.retained_frames IS NULL OR p.index_pending THEN 'unknown' WHEN p.retained_frames=p.completed_frames THEN 'complete' ELSE 'incomplete' END AS face_backfill_status,
 k.input_sha256,k.published_at,greatest(f.observed,p.observed) AS identity_observed,
 (coalesce(p.index_pending,false) OR coalesce(fi.pending,false) OR (k.input_sha256 IS NOT NULL AND NOT EXISTS(SELECT 1 FROM publications ready WHERE ready.asset=c.asset))) AS query_index_pending,
 coalesce(ag.saved_action_link_unresolved,false) AS saved_action_link_unresolved,
 coalesce(ag.missing_openlabel_mapping,false) AS missing_openlabel_mapping
 FROM committed c LEFT JOIN people_coverage f USING(asset) LEFT JOIN processing p USING(asset) LEFT JOIN publication_keys k USING(asset) LEFT JOIN action_gaps ag USING(asset) LEFT JOIN face_index_status fi USING(asset)
), classified AS MATERIALIZED (
 SELECT c.*,array_remove(ARRAY[
 CASE WHEN face_backfill_status='incomplete' THEN 'face_backfill_incomplete' END,
 CASE WHEN face_backfill_status='unknown' THEN 'face_backfill_unknown' END,
 CASE WHEN face_count=0 THEN 'no_retained_faces' END,
 CASE WHEN named_face_count<face_count THEN 'unnamed_face' END,
 CASE WHEN linked_people<named_people OR face_count>named_face_count THEN 'missing_individual_action' END,
 CASE WHEN input_sha256 IS NULL THEN 'saved_summary_missing' END,
 CASE WHEN saved_action_link_unresolved THEN 'saved_action_link_unresolved' END,
 CASE WHEN query_index_pending THEN 'query_index_pending' END,
 CASE WHEN missing_openlabel_mapping THEN 'missing_openlabel_mapping' END],NULL) AS gaps FROM coverage c
), selected AS MATERIALIZED (
 SELECT * FROM classified WHERE (%(face_backfill)s='any' OR face_backfill_status=%(face_backfill)s) AND
 CASE WHEN %(view)s='gaps' THEN cardinality(gaps)>0 AND (%(gap)s='all' OR %(gap)s=ANY(gaps))
 ELSE linked_people>0 AND (%(coverage)s='any' OR (linked_people=named_people AND named_face_count=face_count AND face_backfill_status='complete')) END
), page AS MATERIALIZED (
 SELECT * FROM selected WHERE %(after)s::text IS NULL OR asset>%(after)s ORDER BY asset LIMIT %(limit)s
)
SELECT jsonb_build_object(
 'generation',md5(coalesce((SELECT string_agg(asset||source_sha256||binding_digest||run||coalesce(input_sha256,'')||coalesce(identity_observed::text,''),',' ORDER BY asset) FROM classified),'')||%(names)s),
 'counts_complete',NOT EXISTS(SELECT 1 FROM classified WHERE query_index_pending),
 'counts',(SELECT jsonb_build_object('indexed_videos',count(*),
  'videos_with_faces',count(*) FILTER(WHERE face_count>0),
  'videos_with_named_faces',count(*) FILTER(WHERE named_people>0),
  'videos_with_individually_linked_actions',count(*) FILTER(WHERE linked_people>0),
  'videos_with_named_faces_and_actions',count(*) FILTER(WHERE linked_people>0),
  'videos_all_named_people_linked',count(*) FILTER(WHERE linked_people>0 AND linked_people=named_people AND named_face_count=face_count),
  'videos_face_backfill_complete',count(*) FILTER(WHERE face_backfill_status='complete'),
  'videos_face_backfill_incomplete',count(*) FILTER(WHERE face_backfill_status='incomplete'),
  'videos_face_backfill_unknown',count(*) FILTER(WHERE face_backfill_status='unknown'),
  'videos_with_gaps',count(*) FILTER(WHERE cardinality(gaps)>0),
  'matching_videos',(SELECT count(*) FROM selected)) FROM classified),
 'gap_counts',(SELECT coalesce(jsonb_object_agg(gap,n),'{}') FROM (SELECT gap,count(*) n FROM classified CROSS JOIN LATERAL unnest(gaps) gap GROUP BY gap) x),
 'results',coalesce((SELECT jsonb_agg(to_jsonb(p)||jsonb_build_object(
  'immich_url','https://immich.app.home.panderosystems.com/photos/'||p.asset,
  'face_backfill',jsonb_build_object('status',p.face_backfill_status,'complete',CASE WHEN p.face_backfill_status='unknown' THEN NULL ELSE p.face_backfill_status='complete' END,'retained_frames',p.retained_frames,'completed_frames',p.completed_frames),
  'people',coalesce((SELECT jsonb_agg(jsonb_build_object('person_id',person_id,'name',name)) FROM (SELECT DISTINCT person_id,name FROM faces WHERE asset=p.asset AND name IS NOT NULL) n),'[]'),
  'actions',coalesce((SELECT jsonb_agg(jsonb_build_object('person_id',claim->>'person_id','name',current_name,
     'saved_name',claim->>'name','value',claim->>'value','explicit',explicit,'evidence',claim->'identity_evidence',
     'openlabel_code',claim->>'openlabel_code') ORDER BY action_id) FROM actions WHERE asset=p.asset AND explicit),'[]')) ORDER BY p.asset) FROM page p),'[]'))
'''


def run(plan: dict, limit: int, cursor: str | None = None) -> dict:
    """Execute the saved-video provider without composing or running inference."""
    from .api import read_database
    options(plan)
    started=time.perf_counter()
    # Names are small reference data; matching video rows stay inside PostgreSQL.
    with immich_reader() as native:
        names=[dict(person_id=p,name=n) for p,n in native.execute('''SELECT "personGroupId"::text,min(btrim(name))
            FROM person WHERE NOT "isHidden" AND nullif(btrim(name),'') IS NOT NULL
            GROUP BY "personGroupId" HAVING count(DISTINCT btrim(name))=1 ORDER BY 1''').fetchall()]
    serialized=json.dumps(names,sort_keys=True,separators=(',',':'))
    cursor_generation=PROFILE+':'+COMPOSER_VERSION
    after=read_cursor(cursor,cursor_generation,plan)
    with read_database('15s') as db:
        db.execute('SET LOCAL jit=off')
        db.execute('SET LOCAL enable_nestloop=off')
        db.execute("SET LOCAL work_mem='128MB'")
        result=db.execute(SQL,dict(composer=COMPOSER_VERSION,names=serialized,after=after,limit=limit+1,**plan)).fetchone()[0]
    generation=result.pop('generation')
    more=len(result['results'])>limit
    result['results']=result['results'][:limit]
    result.update(next_cursor=cursor_for(cursor_generation,plan,result['results'][-1]['asset']) if more else None,
        result_count=len(result['results']),snapshot=generation,query_seconds=round(time.perf_counter()-started,4),
        source_profile=PROFILE,pagination_consistency='live_keyset',counts_consistency='one_pipeline_database_snapshot',bounded_top_k=False,execution_model_calls='none',queue_dispatch=False,
        identity_authority='retained_native_face_backfill_checkpoint_with_current_person_labels',
        native_face_assignments_rechecked=False,canonical_openlabel_verified=False,
        scope_note='Distinct source-current committed videos, not photos or frame counts. Face assignments are saved backfill evidence; names are a separate current Immich read. Completion is processing completion, not identity correctness. Missing OpenLABEL mappings remain gaps. No action is inferred from co-presence.')
    return result
