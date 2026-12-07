-- PR-reviewed migration run as the existing database operator. No media writes.
DO $$ BEGIN
 IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname='video_summary_composer') THEN
  CREATE ROLE video_summary_composer LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION;
 END IF;
END $$;
DO $$ BEGIN
 IF EXISTS (SELECT FROM pg_roles WHERE rolname='video_summary_composer'
    AND (rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls))
    OR EXISTS (SELECT FROM pg_auth_members WHERE member=(SELECT oid FROM pg_roles WHERE rolname='video_summary_composer')) THEN
  RAISE EXCEPTION 'unexpected_composer_role_privileges';
 END IF;
END $$;
ALTER ROLE video_summary_composer SET statement_timeout='20s';
CREATE SCHEMA IF NOT EXISTS video_summary_publications;
REVOKE ALL ON SCHEMA video_summary_publications FROM PUBLIC;
CREATE TABLE IF NOT EXISTS video_summary_publications.revisions (
 asset text NOT NULL, composer_version text NOT NULL, input_sha256 text NOT NULL,
 source_sha256 text NOT NULL, binding_digest text NOT NULL, run text NOT NULL,
 summary_receipt_sha256 text NOT NULL, payload jsonb NOT NULL, payload_sha256 text NOT NULL,
 published_at timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY(asset,composer_version,input_sha256),
 CHECK(length(input_sha256)=64 AND length(payload_sha256)=64));
CREATE TABLE IF NOT EXISTS video_summary_publications.runs (
 run uuid PRIMARY KEY, report jsonb NOT NULL, recorded_at timestamptz NOT NULL DEFAULT now());
GRANT CONNECT ON DATABASE photo_enrichment TO video_summary_composer;
GRANT USAGE ON SCHEMA video_summary_publications TO video_summary_composer,video_summary_reader;
GRANT SELECT ON ALL TABLES IN SCHEMA video_summary_publications TO video_summary_composer,video_summary_reader;
GRANT INSERT ON ALL TABLES IN SCHEMA video_summary_publications TO video_summary_composer;
