#!/usr/bin/env bash
# Initialize only Daft's role/schema using the existing DB-namespace admin Secret.
set -euo pipefail
umask 077
if ! psql -Xq -v ON_ERROR_STOP=1 > /tmp/daft-pg-bootstrap.out 2>/tmp/daft-pg-bootstrap.err <<'SQL'
\getenv daft_password DAFT_PASSWORD
\getenv target_database PGDATABASE
SELECT format('CREATE ROLE household_video_daft LOGIN PASSWORD %L', :'daft_password')
WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname='household_video_daft') \gexec
SELECT format('ALTER ROLE household_video_daft NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION LOGIN PASSWORD %L', :'daft_password') \gexec
GRANT CONNECT ON DATABASE :"target_database" TO household_video_daft;
CREATE SCHEMA IF NOT EXISTS household_video_daft AUTHORIZATION household_video_daft;
ALTER SCHEMA household_video_daft OWNER TO household_video_daft;
GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA household_video_daft TO household_video_daft;
GRANT USAGE ON SCHEMA household_video_index TO household_video_daft;
GRANT SELECT ON household_video_index.partitions, household_video_index.frames, household_video_index.observations TO household_video_daft;
SQL
then
  echo 'Daft PostgreSQL role bootstrap failed; private SQL error retained in container' >&2
  exit 1
fi
rm -f /tmp/daft-pg-bootstrap.out /tmp/daft-pg-bootstrap.err
echo 'Daft PostgreSQL role and isolated schema ready'
