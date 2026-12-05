-- Close the first-reference/update race without changing normal publish reads.
-- Specialist rows already use append-only source ownership; enforce it in PG.
CREATE OR REPLACE FUNCTION household_video_action_evaluation.keep_linked_specialist_owner() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 IF (NEW.asset,NEW.source_sha256,NEW.binding_digest) IS DISTINCT FROM
    (OLD.asset,OLD.source_sha256,OLD.binding_digest) THEN
   RAISE EXCEPTION 'linked specialist ownership is immutable' USING ERRCODE='23503';
 END IF;
 RETURN NEW;
END $$;
