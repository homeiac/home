-- Small native headers let the reader validate projection freshness without
-- reading/decompressing evidence JSON. Build online after the source PR merges.
CREATE INDEX CONCURRENTLY IF NOT EXISTS summary_action_frame_receipt
 ON public.household_video_native_face_frames (asset, source_version, sample_id)
 INCLUDE (frame_asset, receipt_sha256, observed);
CREATE INDEX CONCURRENTLY IF NOT EXISTS summary_action_face_receipt
 ON public.household_video_native_faces (asset, source_version, face_id, frame_asset)
 INCLUDE (receipt_sha256, observed);
CREATE INDEX CONCURRENTLY IF NOT EXISTS summary_action_retained_frame
 ON household_video_index.frame_data (asset, sample)
 INCLUDE (frame_digest, pts, time_base, origin_pts);

-- Compare derived receipt headers without fetching every wide fact row.
CREATE INDEX CONCURRENTLY IF NOT EXISTS summary_action_projected_frame_receipt
 ON video_action_queries.frame_facts (asset, source_version, sample_id)
 INCLUDE (receipt_sha256, observed);
CREATE INDEX CONCURRENTLY IF NOT EXISTS summary_action_projected_face_receipt
 ON video_action_queries.face_facts (asset, source_version, face_id, frame_asset)
 INCLUDE (receipt_sha256, observed);
