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

-- Small per-video/person coverage. API requests need video links, not frame rows.
-- Replace the old frame-join definition once; repeat provisioning preserves data.
DO $$ BEGIN
 IF EXISTS (SELECT 1 FROM pg_matviews WHERE schemaname='video_action_queries'
   AND matviewname='face_coverage' AND definition LIKE '%frame_facts%') THEN
  DROP MATERIALIZED VIEW video_action_queries.face_coverage;
 END IF;
END $$;
CREATE MATERIALIZED VIEW IF NOT EXISTS video_action_queries.face_coverage AS
 SELECT f.asset,f.source_version,f.source_sha256,b.binding_digest,
 coalesce(CASE WHEN i.face_id IS NOT NULL THEN i.person_id::text ELSE f.person_id END,'') AS person_id,
 count(*)::int AS face_count,max(greatest(f.observed,i.observed)) AS observed
 FROM video_action_queries.face_facts f
 JOIN household_video_index.partition_data p ON p.asset=f.asset AND p.source_version=f.source_sha256
 JOIN household_video_index.provenance_data b ON b.asset=f.asset
 LEFT JOIN public.household_video_native_face_identity_current i ON
 (i.asset,i.source_version,i.face_id,i.frame_asset)=(f.asset,f.source_version,f.face_id,f.frame_asset)
 WHERE f.geometry_status='in_bounds'
 GROUP BY f.asset,f.source_version,f.source_sha256,b.binding_digest,
 coalesce(CASE WHEN i.face_id IS NOT NULL THEN i.person_id::text ELSE f.person_id END,'') WITH NO DATA;
CREATE UNIQUE INDEX IF NOT EXISTS action_face_coverage_key ON video_action_queries.face_coverage
 (asset,source_version,source_sha256,binding_digest,person_id);
-- Presence/completion discovery consumes saved receipts, not frame diagnostics.
-- Populate replacements in this transaction so readers never see empty views.
DO $$ BEGIN
 IF EXISTS (SELECT 1 FROM pg_matviews WHERE schemaname='video_action_queries'
   AND matviewname='frame_coverage' AND definition LIKE '%household_video_index.frames%') THEN
  DROP MATERIALIZED VIEW video_action_queries.frame_coverage;
 END IF;
END $$;
CREATE MATERIALIZED VIEW IF NOT EXISTS video_action_queries.frame_coverage AS
 SELECT asset,source_version,source_sha256,binding_digest,
 count(*) FILTER(WHERE frame_complete)::int AS completed_frames,max(observed) AS observed
 FROM video_action_queries.frame_facts
 WHERE record_sample=sample_id AND sample_source=source_sha256
 GROUP BY asset,source_version,source_sha256,binding_digest WITH DATA;
CREATE UNIQUE INDEX IF NOT EXISTS action_frame_coverage_key ON video_action_queries.frame_coverage
 (asset,source_version,source_sha256,binding_digest);
DO $$ BEGIN
 IF EXISTS (SELECT 1 FROM pg_matviews WHERE schemaname='video_action_queries'
   AND matviewname='retained_coverage' AND definition LIKE '%household_video_index.frames%') THEN
  DROP MATERIALIZED VIEW video_action_queries.retained_coverage;
 END IF;
END $$;
CREATE MATERIALIZED VIEW IF NOT EXISTS video_action_queries.retained_coverage AS
 SELECT asset,source_version AS source_sha256,samples::int AS retained_frames
 FROM household_video_index.partitions WHERE samples>0 WITH DATA;
CREATE UNIQUE INDEX IF NOT EXISTS action_retained_coverage_key ON video_action_queries.retained_coverage(asset,source_sha256);
CREATE TABLE IF NOT EXISTS video_action_queries.coverage_checkpoint (
 singleton boolean PRIMARY KEY CHECK(singleton),checked_at timestamptz NOT NULL,complete boolean NOT NULL);
ALTER MATERIALIZED VIEW video_action_queries.face_coverage OWNER TO video_summary_composer;
ALTER MATERIALIZED VIEW video_action_queries.frame_coverage OWNER TO video_summary_composer;
ALTER MATERIALIZED VIEW video_action_queries.retained_coverage OWNER TO video_summary_composer;
ALTER TABLE video_action_queries.coverage_checkpoint OWNER TO video_summary_composer;
GRANT SELECT ON ALL TABLES IN SCHEMA video_action_queries TO video_summary_reader,video_summary_composer;
GRANT USAGE ON SCHEMA household_video_index TO video_summary_composer;
GRANT SELECT ON household_video_index.frames,household_video_index.partitions,household_video_index.partition_data,household_video_index.provenance_data,
 public.household_video_native_face_identity_current TO video_summary_composer;
