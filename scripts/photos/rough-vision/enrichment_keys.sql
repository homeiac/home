-- Additive ownership keys. Existing immutable results and legacy writers remain valid.
-- Run inside a transaction with lock_timeout; no rewrite/backfill of shared tables.
CREATE TABLE household_video_action_evaluation.video_versions (
 version_id uuid PRIMARY KEY,
 video_id text NOT NULL REFERENCES household_video_index.partition_data(asset),
 source_sha256 text NOT NULL,
 binding_digest text NOT NULL,
 UNIQUE (video_id, source_sha256, binding_digest),
 UNIQUE (version_id, video_id)
);
CREATE TABLE household_video_action_evaluation.video_chunks (
 chunk_id uuid PRIMARY KEY,
 video_id text NOT NULL,
 version_id uuid NOT NULL,
 profile text NOT NULL,
 sampling_revision text NOT NULL,
 start_tick numeric NOT NULL CHECK (start_tick >= 0 AND start_tick = trunc(start_tick)),
 end_tick numeric NOT NULL CHECK (end_tick >= start_tick AND end_tick = trunc(end_tick)),
 time_base_num bigint NOT NULL CHECK (time_base_num > 0),
 time_base_den bigint NOT NULL CHECK (time_base_den > 0),
 extent_kind text NOT NULL CHECK (extent_kind IN ('closed_sample_range','sample_point')),
 CHECK (gcd(time_base_num,time_base_den)=1),
 CHECK (time_base_num=1 AND gcd(gcd(start_tick,end_tick),time_base_den::numeric)=1),
 CHECK ((extent_kind='sample_point') = (start_tick=end_tick)),
 FOREIGN KEY (version_id,video_id) REFERENCES household_video_action_evaluation.video_versions(version_id,video_id),
 UNIQUE (chunk_id,video_id,version_id),
 UNIQUE (version_id,profile,sampling_revision,start_tick,end_tick,time_base_num,time_base_den)
);
CREATE TABLE household_video_action_evaluation.enrichment_runs (
 run text PRIMARY KEY REFERENCES household_video_action_evaluation.model_runs(run),
 video_id text NOT NULL,
 version_id uuid NOT NULL,
 request_digest text NOT NULL,
 receipt jsonb NOT NULL,
 committed_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 FOREIGN KEY (version_id,video_id) REFERENCES household_video_action_evaluation.video_versions(version_id,video_id),
 UNIQUE (run,video_id,version_id)
);
CREATE TABLE household_video_action_evaluation.enrichment_result_keys (
 run text NOT NULL,
 model text NOT NULL,
 window_id text NOT NULL,
 video_id text NOT NULL,
 version_id uuid NOT NULL,
 chunk_id uuid,
 scope_kind text NOT NULL CHECK (scope_kind IN ('video','chunk','legacy_bundle')),
 PRIMARY KEY (run,model,window_id),
 FOREIGN KEY (run,model,window_id) REFERENCES household_video_action_evaluation.model_results(run,model,window_id),
 FOREIGN KEY (run,video_id,version_id) REFERENCES household_video_action_evaluation.enrichment_runs(run,video_id,version_id),
 FOREIGN KEY (chunk_id,video_id,version_id) REFERENCES household_video_action_evaluation.video_chunks(chunk_id,video_id,version_id),
 CHECK ((scope_kind='chunk' AND chunk_id IS NOT NULL AND window_id=chunk_id::text)
     OR (scope_kind IN ('video','legacy_bundle') AND chunk_id IS NULL)),
 CHECK (scope_kind!='video' OR window_id='video'),
 CHECK (model NOT LIKE 'linked_%' OR scope_kind!='legacy_bundle'),
 UNIQUE (run,model,window_id,video_id,version_id)
);
CREATE UNIQUE INDEX enrichment_one_video ON household_video_action_evaluation.enrichment_result_keys(run,model) WHERE scope_kind='video';
CREATE UNIQUE INDEX enrichment_one_chunk ON household_video_action_evaluation.enrichment_result_keys(run,model,chunk_id) WHERE scope_kind='chunk';
CREATE TABLE household_video_action_evaluation.context_references (
 context_id uuid PRIMARY KEY,
 video_id text NOT NULL,
 version_id uuid NOT NULL,
 kind text NOT NULL,
 authority text NOT NULL,
 source_record_id text NOT NULL,
 value_digest text NOT NULL,
 reference jsonb NOT NULL,
 native_sample text,
 specialist_digest text REFERENCES household_video_action_evaluation.rough_visibility_results(digest),
 CHECK ((kind='saved_frame') = (native_sample IS NOT NULL)),
 CHECK ((kind='specialist_result') = (specialist_digest IS NOT NULL)),
 FOREIGN KEY (version_id,video_id) REFERENCES household_video_action_evaluation.video_versions(version_id,video_id),
 FOREIGN KEY (video_id,native_sample) REFERENCES household_video_index.frame_data(asset,sample),
 UNIQUE (context_id,video_id,version_id)
);
CREATE TABLE household_video_action_evaluation.result_context (
 run text NOT NULL, model text NOT NULL, window_id text NOT NULL,
 video_id text NOT NULL, version_id uuid NOT NULL, context_id uuid NOT NULL,
 PRIMARY KEY (run,model,window_id,context_id),
 FOREIGN KEY (run,model,window_id,video_id,version_id) REFERENCES household_video_action_evaluation.enrichment_result_keys(run,model,window_id,video_id,version_id),
 FOREIGN KEY (context_id,video_id,version_id) REFERENCES household_video_action_evaluation.context_references(context_id,video_id,version_id)
);
CREATE FUNCTION household_video_action_evaluation.require_specialist_owner() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 IF NEW.specialist_digest IS NOT NULL AND NOT EXISTS (
   SELECT 1 FROM household_video_action_evaluation.rough_visibility_results s
   JOIN household_video_action_evaluation.video_versions v
     ON v.video_id=s.asset AND v.source_sha256=s.source_sha256 AND v.binding_digest=s.binding_digest
   WHERE s.digest=NEW.specialist_digest AND v.version_id=NEW.version_id AND v.video_id=NEW.video_id) THEN
   RAISE EXCEPTION 'specialist context has wrong video/version' USING ERRCODE='23503';
 END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER specialist_context_owner BEFORE INSERT OR UPDATE
 ON household_video_action_evaluation.context_references FOR EACH ROW
 EXECUTE FUNCTION household_video_action_evaluation.require_specialist_owner();
CREATE FUNCTION household_video_action_evaluation.keep_linked_specialist_owner() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 IF (NEW.asset,NEW.source_sha256,NEW.binding_digest) IS DISTINCT FROM
    (OLD.asset,OLD.source_sha256,OLD.binding_digest) THEN
   RAISE EXCEPTION 'linked specialist ownership is immutable' USING ERRCODE='23503';
 END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER linked_specialist_keeps_owner BEFORE UPDATE
 ON household_video_action_evaluation.rough_visibility_results FOR EACH ROW
 EXECUTE FUNCTION household_video_action_evaluation.keep_linked_specialist_owner();
CREATE FUNCTION household_video_action_evaluation.immutable_video_version() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 IF NEW IS DISTINCT FROM OLD THEN
   RAISE EXCEPTION 'registered video version is immutable' USING ERRCODE='23503';
 END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER video_version_is_immutable BEFORE UPDATE
 ON household_video_action_evaluation.video_versions FOR EACH ROW
 EXECUTE FUNCTION household_video_action_evaluation.immutable_video_version();
CREATE TABLE household_video_action_evaluation.result_dependencies (
 run text NOT NULL, model text NOT NULL, window_id text NOT NULL,
 video_id text NOT NULL, version_id uuid NOT NULL,
 parent_run text NOT NULL, parent_model text NOT NULL, parent_window text NOT NULL,
 PRIMARY KEY (run,model,window_id,parent_run,parent_model,parent_window),
 FOREIGN KEY (run,model,window_id,video_id,version_id) REFERENCES household_video_action_evaluation.enrichment_result_keys(run,model,window_id,video_id,version_id),
 FOREIGN KEY (parent_run,parent_model,parent_window,video_id,version_id) REFERENCES household_video_action_evaluation.enrichment_result_keys(run,model,window_id,video_id,version_id)
);
-- A new writer cannot bypass ownership by inserting only a legacy-shaped row.
CREATE FUNCTION household_video_action_evaluation.require_enrichment_key() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 IF NEW.model LIKE 'linked_%' AND NOT EXISTS (
   SELECT 1 FROM household_video_action_evaluation.enrichment_result_keys k
   WHERE (k.run,k.model,k.window_id)=(NEW.run,NEW.model,NEW.window_id)) THEN
   RAISE EXCEPTION 'linked result requires typed ownership' USING ERRCODE='23503';
 END IF;
 RETURN NEW;
END $$;
CREATE CONSTRAINT TRIGGER linked_result_requires_owner
 AFTER INSERT OR UPDATE ON household_video_action_evaluation.model_results
 DEFERRABLE INITIALLY DEFERRED FOR EACH ROW
 EXECUTE FUNCTION household_video_action_evaluation.require_enrichment_key();
CREATE FUNCTION household_video_action_evaluation.keep_enrichment_key() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 IF OLD.model LIKE 'linked_%' AND EXISTS (
   SELECT 1 FROM household_video_action_evaluation.model_results r
   WHERE (r.run,r.model,r.window_id)=(OLD.run,OLD.model,OLD.window_id)) AND NOT EXISTS (
   SELECT 1 FROM household_video_action_evaluation.enrichment_result_keys k
   WHERE (k.run,k.model,k.window_id)=(OLD.run,OLD.model,OLD.window_id)) THEN
   RAISE EXCEPTION 'linked result cannot lose ownership' USING ERRCODE='23503';
 END IF;
 RETURN OLD;
END $$;
CREATE CONSTRAINT TRIGGER linked_result_keeps_owner
 AFTER DELETE OR UPDATE ON household_video_action_evaluation.enrichment_result_keys
 DEFERRABLE INITIALLY DEFERRED FOR EACH ROW
 EXECUTE FUNCTION household_video_action_evaluation.keep_enrichment_key();
