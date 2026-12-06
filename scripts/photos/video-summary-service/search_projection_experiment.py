"""Lightweight source-current search projection over existing saved authorities."""

# No new canonical media index: every request joins the current source/binding and
# latest committed whole-video result. Names/locations here are saved snapshots.
SQL = r"""
WITH sources AS MATERIALIZED (
 SELECT DISTINCT ON (s.asset) s.asset,s.source_version,s.source_sha256,s.binding_digest,
        n.supported
 FROM household_video_action_evaluation.rough_campaign_sources s
 JOIN household_video_index.partition_data n ON n.asset=s.asset AND n.source_version=s.source_sha256
 JOIN household_video_index.provenance_data b ON b.asset=s.asset AND b.binding_digest=s.binding_digest
 ORDER BY s.asset,(s.profile='general-daft-library-v1') DESC,s.source_version
), latest AS MATERIALIZED (
 SELECT DISTINCT ON (src.asset) src.*,k.run,k.model,k.window_id,k.version_id,k.video_id,e.committed_at
 FROM sources src
 JOIN household_video_action_evaluation.video_versions v ON v.video_id=src.asset
   AND v.source_sha256=src.source_sha256 AND v.binding_digest=src.binding_digest
 JOIN household_video_action_evaluation.enrichment_result_keys k USING(video_id,version_id)
 JOIN household_video_action_evaluation.enrichment_runs e USING(run,video_id,version_id)
 WHERE k.model='linked_generic_v1' AND k.scope_kind='video' AND k.window_id='video'
 ORDER BY src.asset,e.committed_at DESC,k.run DESC
), snapshots AS MATERIALIZED (
 SELECT DISTINCT ON (l.video_id,l.version_id,c.kind) l.video_id,l.version_id,c.kind,c.reference
 FROM latest k
 JOIN household_video_action_evaluation.result_context l
   ON (l.video_id,l.version_id,l.model,l.window_id)=(k.video_id,k.version_id,k.model,k.window_id)
 JOIN household_video_action_evaluation.context_references c ON (c.context_id,c.video_id,c.version_id)=(l.context_id,l.video_id,l.version_id)
 JOIN household_video_action_evaluation.model_results original ON (original.run,original.model,original.window_id)=(l.run,l.model,l.window_id)
 JOIN household_video_action_evaluation.enrichment_runs e ON (e.run,e.video_id,e.version_id)=(l.run,l.video_id,l.version_id)
 WHERE c.kind IN ('video_summary_named_people_v1','video_summary_recorded_context_v1')
   AND c.reference->>'original_summary_sha256'=original.receipt_sha256
 ORDER BY l.video_id,l.version_id,c.kind,(c.reference->>'location_status'='available') DESC,e.committed_at DESC,c.context_id DESC
), transcripts AS MATERIALIZED (
 SELECT k.run,jsonb_agg(c.reference) value
 FROM latest k
 JOIN household_video_action_evaluation.result_context l
   ON (l.run,l.model,l.window_id,l.video_id,l.version_id)=(k.run,k.model,k.window_id,k.video_id,k.version_id)
 JOIN household_video_action_evaluation.context_references c ON (c.context_id,c.video_id,c.version_id)=(l.context_id,l.video_id,l.version_id)
 WHERE c.kind='transcript_segments' GROUP BY k.run
), documents AS (
 SELECT k.asset,k.committed_at,k.source_sha256,k.binding_digest,k.version_id,k.run,r.receipt_sha256,
        jsonb_strip_nulls(jsonb_build_object(
          'asset',k.asset,'filename',regexp_replace(k.source_version::jsonb->>0,'^.*/',''),
          'saved_at',extract(epoch FROM k.committed_at),
          'description',r.result#>>'{scope,description,value}',
          'objects',r.result#>>'{scope,objects_setting,value}',
          'activities',jsonb_path_query_array(r.result,'$.scope.actors[*].activity.value') ||
                       jsonb_build_array(r.result#>'{scope,activity,value}'),
          'summarized_duration_seconds',CASE WHEN jsonb_typeof(r.result#>'{scope,end}')='number'
              AND jsonb_typeof(r.result#>'{scope,start}')='number'
              THEN (r.result#>>'{scope,end}')::numeric-(r.result#>>'{scope,start}')::numeric END,
          'pose_observations',k.supported,
          'transcript',jsonb_path_query_array(coalesce(transcripts.value,'[]'::jsonb),'$[*][*].text'),
          'saved_people',jsonb_path_query_array(coalesce(names.reference,'{}'::jsonb),'$.people[*].name'),
          'saved_locations',jsonb_path_query_array(coalesce(loc.reference,'{}'::jsonb),'$.recorded_location.place.*')
        )) AS document
 FROM latest k
 JOIN household_video_action_evaluation.model_results r ON (r.run,r.model,r.window_id)=(k.run,k.model,k.window_id)
 LEFT JOIN transcripts ON transcripts.run=k.run
 LEFT JOIN snapshots names ON names.video_id=k.video_id AND names.version_id=k.version_id AND names.kind='video_summary_named_people_v1'
 LEFT JOIN snapshots loc ON loc.video_id=k.video_id AND loc.version_id=k.version_id AND loc.kind='video_summary_recorded_context_v1'
)
SELECT document,source_sha256,binding_digest,version_id,run,receipt_sha256
FROM documents WHERE jsonb_path_exists(document,%s::jsonpath,%s::jsonb,true)
ORDER BY committed_at DESC,asset LIMIT %s OFFSET %s
"""

FIELDS = {
    'asset':'exact asset UUID (string)',
    'filename':'original filename (string)',
    'saved_at':'publication timestamp, Unix seconds (number), NOT capture time',
    'description':'saved whole-video description (string); lexical search is best effort',
    'objects':'saved objects/setting description (string); lexical search is best effort',
    'activities':'saved anonymous actor/scene activity claims (array of strings); best effort, no person attribution',
    'summarized_duration_seconds':'extent of the saved video scope (number), not guaranteed full media duration',
    'pose_observations':'retained supported pose observation count (number)',
    'transcript':'saved transcript-context text (array of strings), partial, no speaker attribution',
    'saved_people':'saved Immich name snapshot (array of strings), not current identity verification',
    'saved_locations':'saved original recorded place labels (array of strings), not current GPS/visual landmark proof',
}


def sql_for(predicate: str) -> tuple[str, set[str]]:
    """Read only context families used by the predicate; results are a preview."""
    import re
    fields=set(re.findall(r'(?:@|\$)\.([A-Za-z_][A-Za-z0-9_]*)',predicate))
    sql=SQL
    if not fields & {'saved_people','saved_locations'}:
        a=sql.index('snapshots AS MATERIALIZED (');b=sql.index('), transcripts AS MATERIALIZED',a)
        sql=sql[:a]+'''snapshots AS MATERIALIZED (
 SELECT video_id,version_id,NULL::text kind,NULL::jsonb reference FROM latest WHERE false
'''+sql[b:]
    if 'transcript' not in fields:
        a=sql.index('transcripts AS MATERIALIZED (');b=sql.index('), documents AS (',a)
        sql=sql[:a]+'''transcripts AS MATERIALIZED (
 SELECT run,NULL::jsonb value FROM latest WHERE false
'''+sql[b:]
    return sql,fields
