-- Install before backfilling the typed observer projection. Do not rewrite receipts.
SET LOCAL lock_timeout = '3s';

CREATE TABLE IF NOT EXISTS public.household_video_face_observer (
    asset text NOT NULL,
    source_version text NOT NULL,
    sample_id text NOT NULL,
    source_sha256 text,
    observed double precision NOT NULL,
    bridge text,
    upload_created boolean NOT NULL,
    complete boolean NOT NULL,
    PRIMARY KEY (asset, source_version, sample_id),
    FOREIGN KEY (asset, source_version, sample_id)
        REFERENCES public.household_video_native_face_frames (asset, source_version, sample_id)
        ON UPDATE CASCADE ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS household_video_face_observer_current_idx
    ON public.household_video_face_observer
        (asset, source_sha256, sample_id, observed DESC, source_version DESC);

CREATE OR REPLACE FUNCTION public.household_video_face_observer_complete(evidence jsonb)
RETURNS boolean LANGUAGE sql IMMUTABLE PARALLEL SAFE
SET search_path = pg_catalog
AS $$
    SELECT coalesce(evidence->'native'->>'state'='detected' AND (
        evidence->'recognition'->>'complete'='true'
        OR NOT EXISTS (
            SELECT FROM jsonb_array_elements(
                CASE WHEN jsonb_typeof(evidence->'native'->'faces')='array'
                     THEN evidence->'native'->'faces' ELSE '[{}]'::jsonb END
            ) AS face WHERE coalesce(face->>'person_id','')=''
        )
    ),false)
$$;

CREATE OR REPLACE FUNCTION public.household_video_face_observer_sync()
RETURNS trigger LANGUAGE plpgsql
SET search_path = pg_catalog
AS $$
BEGIN
    INSERT INTO public.household_video_face_observer
        (asset,source_version,sample_id,source_sha256,observed,bridge,upload_created,complete)
    VALUES (NEW.asset,NEW.source_version,NEW.sample_id,NEW.evidence->>'source_sha256',NEW.observed,
            NEW.evidence->'native'->>'bridge',
            coalesce(NEW.evidence->'native'->>'upload_created'='true',false),
            public.household_video_face_observer_complete(NEW.evidence))
    ON CONFLICT (asset,source_version,sample_id) DO UPDATE SET
        source_sha256=excluded.source_sha256,observed=excluded.observed,bridge=excluded.bridge,
        upload_created=excluded.upload_created,complete=excluded.complete;
    RETURN NULL;
END
$$;

CREATE OR REPLACE TRIGGER household_video_face_observer_sync
    AFTER INSERT OR UPDATE ON public.household_video_native_face_frames
    FOR EACH ROW EXECUTE FUNCTION public.household_video_face_observer_sync();
