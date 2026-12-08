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

PROFILE = 'saved-video-actions-v2'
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


NAMES_SQL = '''SELECT "personGroupId"::text,min(btrim(name))
 FROM person WHERE NOT "isHidden" AND nullif(btrim(name),'') IS NOT NULL
 GROUP BY "personGroupId" HAVING count(DISTINCT btrim(name))=1 ORDER BY 1'''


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
 SELECT DISTINCT ON(c.asset) c.asset,p.composer_version,p.input_sha256,p.published_at,p.payload_sha256
 FROM committed c JOIN video_summary_publications.revisions p ON p.asset=c.asset
  AND p.source_sha256=c.source_sha256 AND p.binding_digest=c.binding_digest
  AND p.run=c.run AND p.summary_receipt_sha256=c.receipt_sha256
 WHERE p.composer_version=%(composer)s ORDER BY c.asset,p.published_at DESC,p.input_sha256
), publications AS MATERIALIZED (
 SELECT k.asset,f.actions AS actor_actions FROM publication_keys k JOIN video_action_queries.publication_actions f
 ON (f.asset,f.composer_version,f.input_sha256,f.payload_sha256)=(k.asset,k.composer_version,k.input_sha256,k.payload_sha256)
), names AS MATERIALIZED (
 SELECT * FROM jsonb_to_recordset(%(names)s::jsonb) AS p(person_id text,name text)
), processing AS MATERIALIZED (
 SELECT c.asset,r.retained_frames,coalesce(f.completed_frames,0) AS completed_frames,f.observed
 FROM committed c JOIN video_action_queries.retained_coverage r ON r.asset=c.asset AND r.source_sha256=c.source_sha256
 LEFT JOIN video_action_queries.frame_coverage f ON f.asset=c.asset AND f.source_version=c.source_version
  AND f.source_sha256=c.source_sha256 AND f.binding_digest=c.binding_digest
), faces AS MATERIALIZED (
 SELECT f.asset,f.person_id,f.face_count,f.observed,n.name
 FROM committed c JOIN video_action_queries.face_coverage f ON f.asset=c.asset AND f.source_version=c.source_version
  AND f.source_sha256=c.source_sha256 AND f.binding_digest=c.binding_digest
 LEFT JOIN names n USING(person_id)
), raw_actions AS MATERIALIZED (
 SELECT p.asset,a.ordinality AS action_id,a.value AS claim
 FROM publications p CROSS JOIN LATERAL jsonb_array_elements(
  CASE WHEN jsonb_typeof(p.actor_actions)='array'
  THEN p.actor_actions ELSE '[]'::jsonb END) WITH ORDINALITY a
), people_ids AS MATERIALIZED (
 SELECT DISTINCT asset,person_id FROM faces
), actions AS MATERIALIZED (
 SELECT a.*,n.name AS current_name,
 (nullif(btrim(a.claim->>'value'),'') IS NOT NULL
  AND jsonb_typeof(a.claim->'identity_evidence')='array' AND a.claim->'identity_evidence'!='[]'::jsonb
  AND jsonb_typeof(a.claim->'evidence_frames')='array' AND a.claim->'evidence_frames'!='[]'::jsonb
  AND actor.asset IS NOT NULL
  AND NOT EXISTS(SELECT 1 FROM jsonb_array_elements(CASE WHEN jsonb_typeof(a.claim->'identity_evidence')='array' THEN a.claim->'identity_evidence' ELSE '[]'::jsonb END) link
   WHERE (link->>'person_id'=a.claim->>'person_id'
    AND link->>'method'='source_current_keyframe_unique_body_containment'
    AND link->>'track'=a.claim->>'track'
    AND nullif(link->>'face_id','') IS NOT NULL AND nullif(link->>'sample_id','') IS NOT NULL
    AND nullif(link->>'frame_sha256','') IS NOT NULL) IS NOT TRUE)
  AND (NOT a.claim ? 'companion_identity' OR (
   jsonb_typeof(a.claim#>'{companion_identity,identity_evidence}')='array'
   AND a.claim#>'{companion_identity,identity_evidence}'!='[]'::jsonb
   AND companion.asset IS NOT NULL
   AND NOT EXISTS(SELECT 1 FROM jsonb_array_elements(CASE WHEN jsonb_typeof(a.claim#>'{companion_identity,identity_evidence}')='array' THEN a.claim#>'{companion_identity,identity_evidence}' ELSE '[]'::jsonb END) link
    WHERE (link->>'person_id'=a.claim#>>'{companion_identity,person_id}'
     AND link->>'method'='source_current_keyframe_unique_body_containment'
     AND nullif(link->>'face_id','') IS NOT NULL) IS NOT TRUE)))
  AND NOT EXISTS(SELECT 1 FROM jsonb_array_elements(CASE WHEN jsonb_typeof(a.claim->'evidence_frames')='array' THEN a.claim->'evidence_frames' ELSE '[]'::jsonb END) frame
   WHERE NOT EXISTS(SELECT 1 FROM jsonb_array_elements(CASE WHEN jsonb_typeof(a.claim->'identity_evidence')='array' THEN a.claim->'identity_evidence' ELSE '[]'::jsonb END) link WHERE link->'frame_index'=frame))
 ) IS TRUE AS explicit
 FROM raw_actions a LEFT JOIN names n ON n.person_id=a.claim->>'person_id'
 LEFT JOIN people_ids actor ON actor.asset=a.asset AND actor.person_id=a.claim->>'person_id'
 LEFT JOIN people_ids companion ON companion.asset=a.asset AND companion.person_id=a.claim#>>'{companion_identity,person_id}'
), people_coverage AS MATERIALIZED (
 SELECT f.asset,sum(f.face_count)::int AS face_count,coalesce(sum(f.face_count) FILTER(WHERE f.name IS NOT NULL),0)::int AS named_face_count,
 count(DISTINCT f.person_id) FILTER(WHERE f.name IS NOT NULL)::int AS named_people,
 count(DISTINCT f.person_id) FILTER(WHERE a.linked)::int AS linked_people,
 count(DISTINCT f.person_id) FILTER(WHERE f.name IS NOT NULL AND a.linked)::int AS named_linked_people,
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
 coalesce(f.named_linked_people,0) AS named_linked_people,coalesce(f.named_people,0) AS named_people,coalesce(f.linked_people,0) AS linked_people,
 coalesce(p.retained_frames,0) AS retained_frames,coalesce(p.completed_frames,0) AS completed_frames,
 CASE WHEN NOT coalesce((SELECT complete AND checked_at>=now()-interval '10 minutes' FROM video_action_queries.coverage_checkpoint WHERE singleton),false) OR p.retained_frames IS NULL THEN 'unknown' WHEN p.retained_frames=p.completed_frames THEN 'complete' ELSE 'incomplete' END AS face_backfill_status,
 k.input_sha256,k.published_at,greatest(f.observed,p.observed) AS identity_observed,
 (NOT coalesce((SELECT complete AND checked_at>=now()-interval '10 minutes' FROM video_action_queries.coverage_checkpoint WHERE singleton),false) OR (k.input_sha256 IS NOT NULL AND ready.asset IS NULL)) AS query_index_pending,
 coalesce(ag.saved_action_link_unresolved,false) AS saved_action_link_unresolved,
 coalesce(ag.missing_openlabel_mapping,false) AS missing_openlabel_mapping
 FROM committed c LEFT JOIN people_coverage f USING(asset) LEFT JOIN processing p USING(asset) LEFT JOIN publication_keys k USING(asset) LEFT JOIN action_gaps ag USING(asset)
 LEFT JOIN video_action_queries.publication_actions ready ON
 (ready.asset,ready.composer_version,ready.input_sha256,ready.payload_sha256)=
 (k.asset,k.composer_version,k.input_sha256,k.payload_sha256)
), classified AS MATERIALIZED (
 SELECT c.*,CASE WHEN query_index_pending THEN ARRAY['query_index_pending'] ELSE array_remove(ARRAY[
 CASE WHEN face_backfill_status='incomplete' THEN 'face_backfill_incomplete' END,
 CASE WHEN face_backfill_status='unknown' THEN 'face_backfill_unknown' END,
 CASE WHEN face_count=0 THEN 'no_retained_faces' END,
 CASE WHEN named_face_count<face_count THEN 'unnamed_face' END,
 CASE WHEN named_linked_people<named_people OR face_count>named_face_count THEN 'missing_individual_action' END,
 CASE WHEN input_sha256 IS NULL THEN 'saved_summary_missing' END,
 CASE WHEN saved_action_link_unresolved THEN 'saved_action_link_unresolved' END,
 CASE WHEN query_index_pending THEN 'query_index_pending' END,
 CASE WHEN missing_openlabel_mapping THEN 'missing_openlabel_mapping' END],NULL) END AS gaps FROM coverage c
), selected AS MATERIALIZED (
 SELECT * FROM classified WHERE (%(face_backfill)s='any' OR face_backfill_status=%(face_backfill)s) AND
 CASE WHEN %(view)s='gaps' THEN cardinality(gaps)>0 AND (%(gap)s='all' OR %(gap)s=ANY(gaps))
 ELSE NOT query_index_pending AND named_linked_people>0 AND (%(coverage)s='any' OR (named_linked_people=named_people AND named_face_count=face_count AND face_backfill_status='complete')) END
), page AS MATERIALIZED (
 SELECT * FROM selected WHERE %(after)s::text IS NULL OR asset>%(after)s ORDER BY asset LIMIT %(limit)s
)
SELECT jsonb_build_object(
 'generation',md5(coalesce((SELECT string_agg(asset||source_sha256||binding_digest||run||coalesce(input_sha256,'')||coalesce(identity_observed::text,'')||query_index_pending::text,',' ORDER BY asset) FROM classified),'')||%(names)s),
 'evidence_as_of',(SELECT checked_at FROM video_action_queries.coverage_checkpoint WHERE singleton),
 'evidence_freshness','saved_projection_max_age_10_minutes',
 'counts_complete',coalesce((SELECT complete AND checked_at>=now()-interval '10 minutes' FROM video_action_queries.coverage_checkpoint WHERE singleton),false) AND NOT EXISTS(SELECT 1 FROM classified WHERE query_index_pending),
 'counts',(SELECT jsonb_build_object('indexed_videos',count(*),
  'videos_with_faces',count(*) FILTER(WHERE face_count>0),
  'videos_with_named_faces',count(*) FILTER(WHERE named_people>0),
  'videos_with_individually_linked_actions',count(*) FILTER(WHERE linked_people>0),
  'videos_with_named_faces_and_actions',count(*) FILTER(WHERE named_linked_people>0),
  'videos_all_named_people_linked',count(*) FILTER(WHERE linked_people>0 AND named_linked_people=named_people AND named_face_count=face_count),
  'videos_face_backfill_complete',count(*) FILTER(WHERE face_backfill_status='complete'),
  'videos_face_backfill_incomplete',count(*) FILTER(WHERE face_backfill_status='incomplete'),
  'videos_face_backfill_unknown',count(*) FILTER(WHERE face_backfill_status='unknown'),
  'videos_with_gaps',count(*) FILTER(WHERE cardinality(gaps)>0),
  'matching_videos',(SELECT count(*) FROM selected)) FROM classified),
 'gap_counts',(SELECT coalesce(jsonb_object_agg(gap,n),'{}') FROM (SELECT gap,count(*) n FROM classified CROSS JOIN LATERAL unnest(gaps) gap GROUP BY gap) x),
 'results',coalesce((SELECT jsonb_agg(to_jsonb(p)||jsonb_build_object(
  'immich_url','https://immich.app.home.panderosystems.com/photos/'||p.asset,
  'face_backfill',jsonb_build_object('status',CASE WHEN p.query_index_pending THEN 'unknown' ELSE p.face_backfill_status END,'complete',CASE WHEN p.query_index_pending OR p.face_backfill_status='unknown' THEN NULL ELSE p.face_backfill_status='complete' END,'retained_frames',p.retained_frames,'completed_frames',p.completed_frames),
  'people',coalesce((SELECT jsonb_agg(jsonb_build_object('person_id',person_id,'name',name)) FROM (SELECT DISTINCT person_id,name FROM faces WHERE asset=p.asset AND name IS NOT NULL) n),'[]'),
  'actions',coalesce((SELECT jsonb_agg(jsonb_build_object('person_id',claim->>'person_id','name',current_name,
     'saved_name',claim->>'name','value',claim->>'value','explicit',explicit,'evidence',claim->'identity_evidence',
     'openlabel_code',claim->>'openlabel_code') ORDER BY action_id) FROM actions WHERE asset=p.asset AND explicit AND current_name IS NOT NULL),'[]')) ORDER BY p.asset) FROM page p),'[]'))
'''


def run(plan: dict, limit: int, cursor: str | None = None) -> dict:
    """Execute the saved-video provider without composing or running inference."""
    from .api import read_database
    options(plan)
    started=time.perf_counter()
    # Names are small reference data; matching video rows stay inside PostgreSQL.
    with immich_reader() as native:
        names=[dict(person_id=p,name=n) for p,n in native.execute(NAMES_SQL).fetchall()]
    serialized=json.dumps(names,sort_keys=True,separators=(',',':'))
    cursor_generation=PROFILE+':'+COMPOSER_VERSION
    after=read_cursor(cursor,cursor_generation,plan)
    with read_database('15s') as db:
        db.execute('SET LOCAL jit=off')
        db.execute('SET LOCAL enable_nestloop=off')
        db.execute("SET LOCAL work_mem='16MB'; SET LOCAL max_parallel_workers_per_gather=0")
        result=db.execute(SQL,dict(composer=COMPOSER_VERSION,names=serialized,after=after,limit=limit+1,**plan)).fetchone()[0]
    generation=result.pop('generation')
    more=len(result['results'])>limit
    result['results']=result['results'][:limit]
    result.update(next_cursor=cursor_for(cursor_generation,plan,result['results'][-1]['asset']) if more else None,
        result_count=len(result['results']),snapshot=generation,query_seconds=round(time.perf_counter()-started,4),
        source_profile=PROFILE,pagination_consistency='live_keyset',counts_consistency='saved_projection_with_current_source_and_person_labels',bounded_top_k=False,execution_model_calls='none',queue_dispatch=False,
        identity_authority='retained_native_face_backfill_checkpoint_with_current_person_labels',
        native_face_assignments_rechecked=False,canonical_openlabel_verified=False,action_link_authority='saved_publication_identity_links',
        scope_note='Distinct source-current committed videos, not photos or frame counts. Face/action links are saved evidence, not revalidated frame detections. See evidence_as_of for projection freshness. Source bindings and names are checked during the query. Completion is processing completion, not identity correctness. Missing OpenLABEL mappings remain gaps. No action is inferred from co-presence.')
    return result
