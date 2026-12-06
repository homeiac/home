-- Applied by the operator to photo_enrichment, never by the API pod.
-- Passwords are supplied separately over stdin, never in this file.
CREATE ROLE video_summary_reader LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION;
ALTER ROLE video_summary_reader SET default_transaction_read_only=on;
ALTER ROLE video_summary_reader SET statement_timeout='20s';
CREATE ROLE video_summary_publisher LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION;
CREATE SCHEMA video_summary_receipts;
REVOKE ALL ON SCHEMA video_summary_receipts FROM PUBLIC;
CREATE TABLE video_summary_receipts.preparations (
 path text NOT NULL, sha256 text NOT NULL, raw bytea, content_sha256 text,
 checked_at timestamptz NOT NULL, PRIMARY KEY(path,sha256));
CREATE TABLE video_summary_receipts.photos (
 profile text PRIMARY KEY, payload jsonb NOT NULL, checked_at timestamptz NOT NULL);
GRANT CONNECT ON DATABASE photo_enrichment TO video_summary_reader,video_summary_publisher;
GRANT USAGE ON SCHEMA public,household_video_action_evaluation,household_video_index,video_summary_receipts TO video_summary_reader;
GRANT SELECT ON
 household_video_action_evaluation.rough_campaign_sources,
 household_video_action_evaluation.enrichment_result_keys,
 household_video_action_evaluation.video_versions,
 household_video_action_evaluation.rough_tasks,
 household_video_action_evaluation.enrichment_runs,
 household_video_action_evaluation.model_results,
 household_video_action_evaluation.result_context,
 household_video_action_evaluation.context_references,
 household_video_action_evaluation.result_dependencies,
 household_video_action_evaluation.current_rough_visibility,
 household_video_index.partition_data,household_video_index.provenance_data,
 household_video_index.frames,household_video_index.observations,
 public.household_video_native_faces,public.household_video_native_face_identity_current,
 public.household_video_native_face_frames,public.household_video_current_actions,
 public.photo_place_cache,
 video_summary_receipts.preparations,video_summary_receipts.photos
 TO video_summary_reader;
GRANT USAGE ON SCHEMA household_video_action_evaluation,video_summary_receipts TO video_summary_publisher;
GRANT SELECT ON household_video_action_evaluation.rough_tasks TO video_summary_publisher;
GRANT SELECT,INSERT,UPDATE ON video_summary_receipts.preparations,video_summary_receipts.photos TO video_summary_publisher;
