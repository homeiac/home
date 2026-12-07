-- Each statement runs separately, outside a transaction, so source writers continue.
CREATE INDEX CONCURRENTLY IF NOT EXISTS summary_keys_video_version
 ON household_video_action_evaluation.enrichment_result_keys
 (video_id,version_id,model,scope_kind,run);
CREATE INDEX CONCURRENTLY IF NOT EXISTS summary_runs_video_version
 ON household_video_action_evaluation.enrichment_runs
 (video_id,version_id,committed_at DESC,run);
CREATE INDEX CONCURRENTLY IF NOT EXISTS summary_context_video_version
 ON household_video_action_evaluation.result_context
 (video_id,version_id,model,window_id,run);
CREATE INDEX CONCURRENTLY IF NOT EXISTS summary_tasks_asset_kind
 ON household_video_action_evaluation.rough_tasks
 (asset,kind,status,profile,updated DESC);
