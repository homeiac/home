-- Derived facts only: no model calls, changes to source evidence, or queue writes.
CREATE SCHEMA IF NOT EXISTS video_action_queries;
REVOKE ALL ON SCHEMA video_action_queries FROM PUBLIC;
CREATE TABLE IF NOT EXISTS video_action_queries.frame_facts (
 asset text NOT NULL,source_version text NOT NULL,sample_id text NOT NULL,
 frame_asset uuid NOT NULL,receipt_sha256 text NOT NULL,observed double precision NOT NULL,
 source_sha256 text,binding_digest text,record_sample text,sample_source text,
 frame_digest text,pts text,time_base text,origin_pts text,extent jsonb,frame_complete boolean NOT NULL,
 previous_receipt text,previous_observed double precision,
 PRIMARY KEY(asset,source_version,sample_id));
CREATE TABLE IF NOT EXISTS video_action_queries.face_facts (
 asset text NOT NULL,source_version text NOT NULL,face_id uuid NOT NULL,frame_asset uuid NOT NULL,
 receipt_sha256 text NOT NULL,observed double precision NOT NULL,
 source_sha256 text,sample_id text,frame_sha256 text,person_id text,geometry_status text,box jsonb,image_size jsonb,
 previous_receipt text,previous_observed double precision,
 PRIMARY KEY(asset,source_version,face_id,frame_asset));
CREATE TABLE IF NOT EXISTS video_action_queries.publication_actions (
 asset text NOT NULL,composer_version text NOT NULL,input_sha256 text NOT NULL,
 payload_sha256 text NOT NULL,actions jsonb NOT NULL,
 PRIMARY KEY(asset,composer_version,input_sha256));
GRANT USAGE ON SCHEMA video_action_queries TO video_summary_reader,video_summary_composer;
GRANT SELECT ON ALL TABLES IN SCHEMA video_action_queries TO video_summary_reader,video_summary_composer;
GRANT INSERT,UPDATE ON video_action_queries.frame_facts,video_action_queries.face_facts TO video_summary_composer;
GRANT INSERT ON video_action_queries.publication_actions TO video_summary_composer;
GRANT SELECT ON public.household_video_native_face_frames,public.household_video_native_faces TO video_summary_composer;

-- The existing publisher owns only these derived tables, enabling ANALYZE after refresh.
ALTER TABLE video_action_queries.frame_facts OWNER TO video_summary_composer;
ALTER TABLE video_action_queries.face_facts OWNER TO video_summary_composer;
ALTER TABLE video_action_queries.publication_actions OWNER TO video_summary_composer;
