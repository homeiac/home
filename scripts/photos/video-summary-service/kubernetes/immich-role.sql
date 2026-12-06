-- Exact tables queried by immich.records; no API key or mutation privileges.
CREATE ROLE video_summary_reader LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION;
ALTER ROLE video_summary_reader SET default_transaction_read_only=on;
ALTER ROLE video_summary_reader SET statement_timeout='15s';
GRANT CONNECT ON DATABASE immich TO video_summary_reader;
GRANT USAGE ON SCHEMA public TO video_summary_reader;
GRANT SELECT ON asset,asset_exif,asset_job_status,tag_asset,tag,asset_ocr,asset_face,person TO video_summary_reader;
