-- Separate writer can change only query-library records, never media/index rows.
CREATE ROLE video_summary_librarian LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION;
ALTER ROLE video_summary_librarian SET statement_timeout='10s';
CREATE SCHEMA video_summary_queries;
REVOKE ALL ON SCHEMA video_summary_queries FROM PUBLIC;
CREATE TABLE video_summary_queries.definitions (
 query_id uuid NOT NULL, revision integer NOT NULL CHECK(revision>0), definition jsonb NOT NULL,
 definition_sha256 text NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY(query_id,revision));
CREATE TABLE video_summary_queries.heads (
 query_id uuid PRIMARY KEY, revision integer NOT NULL,
 FOREIGN KEY(query_id,revision) REFERENCES video_summary_queries.definitions);
CREATE TABLE video_summary_queries.bindings (
 query_hash text PRIMARY KEY, query_text text NOT NULL, query_id uuid NOT NULL,
 revision integer NOT NULL, params jsonb NOT NULL, contract text NOT NULL,
 updated_at timestamptz NOT NULL DEFAULT now(),
 FOREIGN KEY(query_id,revision) REFERENCES video_summary_queries.definitions);
GRANT CONNECT ON DATABASE photo_enrichment TO video_summary_librarian;
GRANT USAGE ON SCHEMA video_summary_queries TO video_summary_librarian,video_summary_reader;
GRANT SELECT ON ALL TABLES IN SCHEMA video_summary_queries TO video_summary_librarian,video_summary_reader;
GRANT INSERT ON video_summary_queries.definitions TO video_summary_librarian;
GRANT INSERT,UPDATE ON video_summary_queries.heads,video_summary_queries.bindings TO video_summary_librarian;
