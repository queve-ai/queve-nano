#!/bin/sh
# The database of the AI services, in the PostgreSQL that FerretDB has below, because it already has pgvector. It runs at
# every start, because they can be added later. Their user has no power over the rest of the server.
set -eu

export PGPASSWORD="$CHAT_DB_PASSWORD"
psql --set ON_ERROR_STOP=1 --quiet --host documentdb --username chat --dbname postgres \
  --set password="$PASSWORD" <<'SQL'
SELECT 'CREATE ROLE services LOGIN' WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'services') \gexec
ALTER ROLE services PASSWORD :'password';
-- Privacy: a statement in the logs can carry content.
ALTER ROLE services SET log_min_messages = 'fatal';
ALTER ROLE services SET log_min_error_statement = 'panic';
SELECT 'CREATE DATABASE services OWNER services' WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'services') \gexec
REVOKE CONNECT ON DATABASE services FROM PUBLIC;
REVOKE CONNECT ON DATABASE postgres FROM PUBLIC;
\connect services
CREATE EXTENSION IF NOT EXISTS vector;
SQL
