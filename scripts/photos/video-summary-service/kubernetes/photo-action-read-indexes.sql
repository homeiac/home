-- Cover the live native facts used for saved-action counts without scanning
-- unrelated EXIF payloads or face embeddings. No native row values are changed.
CREATE INDEX CONCURRENTLY IF NOT EXISTS summary_photo_face_coverage
 ON public.asset_face ("ownerId", "assetId")
 INCLUDE (id, "personGroupId", "boundingBoxX1", "boundingBoxY1", "boundingBoxX2", "boundingBoxY2", "imageWidth", "imageHeight", "deletedAt", "isVisible");
CREATE INDEX CONCURRENTLY IF NOT EXISTS summary_photo_source_size
 ON public.asset_exif ("assetId") INCLUDE ("fileSizeInByte");
CREATE INDEX CONCURRENTLY IF NOT EXISTS summary_photo_source_scope
 ON public.asset ("ownerId", "libraryId", type)
 INCLUDE (id, checksum, "originalFileName", "fileCreatedAt", "fileModifiedAt", "deletedAt", "isOffline", visibility);
