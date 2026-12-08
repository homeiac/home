-- Derived, immutable copies of the existing private photo action query index.
-- Native Immich visibility, source versions, geometry and names remain live reads.
CREATE SCHEMA IF NOT EXISTS photo_action_queries;
REVOKE ALL ON SCHEMA photo_action_queries FROM PUBLIC;
CREATE TABLE IF NOT EXISTS photo_action_queries.snapshots (
 digest text PRIMARY KEY CHECK (digest ~ '^[0-9a-f]{64}$'),
 manifest jsonb NOT NULL, payload text NOT NULL,
 imported_at timestamptz NOT NULL DEFAULT now(),
 CHECK(encode(sha256(convert_to(payload,'UTF8')),'hex')=digest));
CREATE TABLE IF NOT EXISTS photo_action_queries.head (
 singleton boolean PRIMARY KEY DEFAULT true CHECK(singleton),
 digest text NOT NULL REFERENCES photo_action_queries.snapshots);
CREATE TABLE IF NOT EXISTS photo_action_queries.photos (
 snapshot text NOT NULL REFERENCES photo_action_queries.snapshots,asset uuid NOT NULL,
 checksum text NOT NULL,modified timestamptz,size bigint,state text NOT NULL,reason text NOT NULL,media text NOT NULL,
 PRIMARY KEY(snapshot,asset));
CREATE TABLE IF NOT EXISTS photo_action_queries.faces (
 snapshot text NOT NULL,asset uuid NOT NULL,id uuid NOT NULL,box double precision[] NOT NULL,
 PRIMARY KEY(snapshot,asset,id),FOREIGN KEY(snapshot,asset) REFERENCES photo_action_queries.photos);
CREATE TABLE IF NOT EXISTS photo_action_queries.actions (
 snapshot text NOT NULL,asset uuid NOT NULL,face uuid NOT NULL,id text NOT NULL,code text NOT NULL,
 verb text NOT NULL,target uuid,role text NOT NULL,unresolved boolean NOT NULL,
 FOREIGN KEY(snapshot,asset,face) REFERENCES photo_action_queries.faces);
CREATE INDEX IF NOT EXISTS photo_action_actor_lookup ON photo_action_queries.actions(snapshot,asset,face);
GRANT USAGE ON SCHEMA photo_action_queries TO video_summary_reader;
GRANT SELECT ON ALL TABLES IN SCHEMA photo_action_queries TO video_summary_reader;
