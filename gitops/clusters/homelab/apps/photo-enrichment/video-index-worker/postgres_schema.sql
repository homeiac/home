-- Derived video search projection. Native descriptors/outbox remain authority.
CREATE SCHEMA IF NOT EXISTS household_video_index;
CREATE TABLE IF NOT EXISTS household_video_index.state (
 id integer PRIMARY KEY CHECK(id=1), baseline_revision text NOT NULL,
 baseline_sha256 text NOT NULL, baseline_counts jsonb NOT NULL,
 ready boolean NOT NULL DEFAULT false, created_at timestamptz NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS household_video_index.events (
 event text PRIMARY KEY, asset text NOT NULL, source_version text NOT NULL,
 profile text NOT NULL, attempt text NOT NULL, output_sha256 text NOT NULL,
 descriptor_sha256 text NOT NULL, accepted_at double precision NOT NULL,
 confirmed boolean NOT NULL DEFAULT false, created_at timestamptz NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS household_video_index.partition_data (
 asset text PRIMARY KEY, source_version text, evidence_key text, manifest text,
 payload_digest text, samples bigint, occurrences bigint, supported bigint,
 access_state text, introduced_event text REFERENCES household_video_index.events(event));
CREATE TABLE IF NOT EXISTS household_video_index.provenance_data (
 asset text PRIMARY KEY REFERENCES household_video_index.partition_data(asset),
 binding_digest text, policy text);
CREATE TABLE IF NOT EXISTS household_video_index.observation_data (
 asset text REFERENCES household_video_index.partition_data(asset), occurrence text,
 sample text, track text, time double precision, pts bigint, time_base text,
 origin_pts bigint, binding text, pose bigint, wrist_speed double precision,
 frame_path text, frame_digest text, landmarks text, PRIMARY KEY(asset,occurrence));
CREATE TABLE IF NOT EXISTS household_video_index.frame_data (
 asset text REFERENCES household_video_index.partition_data(asset), sample text,
 pts bigint, time_base text, origin_pts bigint, frame_path text, frame_digest text,
 metadata jsonb NOT NULL, PRIMARY KEY(asset,sample));
CREATE INDEX IF NOT EXISTS video_temporal_motion ON household_video_index.observation_data(wrist_speed,asset,time);
CREATE INDEX IF NOT EXISTS video_temporal_track ON household_video_index.observation_data(asset,track,time);
CREATE OR REPLACE VIEW household_video_index.partitions AS
 SELECT p.* FROM household_video_index.partition_data p LEFT JOIN household_video_index.events e
 ON e.event=p.introduced_event WHERE p.introduced_event IS NULL OR e.confirmed;
CREATE OR REPLACE VIEW household_video_index.observations AS
 SELECT o.* FROM household_video_index.observation_data o JOIN household_video_index.partitions p USING(asset);
CREATE OR REPLACE VIEW household_video_index.frames AS
 SELECT f.* FROM household_video_index.frame_data f JOIN household_video_index.partitions p USING(asset);
