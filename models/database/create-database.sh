#!/bin/sh
# Runs at every start, because a deployment that already exists needs it too.
set -eu

export PGPASSWORD="$POSTGRES_PASSWORD"
psql --set ON_ERROR_STOP=1 --quiet --host postgres --username litellm --dbname postgres \
  --set password="$NANO_DB_PASSWORD" <<'SQL'
SELECT 'CREATE USER nano' WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'nano') \gexec
ALTER USER nano PASSWORD :'password';
-- Privacy: a statement in the logs can carry the content of a batch.
ALTER USER nano SET log_min_messages = 'fatal';
ALTER USER nano SET log_min_error_statement = 'panic';
SELECT 'CREATE DATABASE nano OWNER nano'
  WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'nano') \gexec
REVOKE CONNECT ON DATABASE nano FROM PUBLIC;
SQL
