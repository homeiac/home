-- Source-bound frame lookup for the composable people catalog.
-- Build online outside a transaction; retain native UUID equality in the query.
CREATE INDEX CONCURRENTLY IF NOT EXISTS summary_face_frame_lookup
 ON public.household_video_native_face_frames
 (frame_asset,asset,sample_id);
