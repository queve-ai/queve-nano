#!/bin/sh
# A user and a database for a component. It runs at every start, because a module can be added later.
set -eu

export PGPASSWORD="$POSTGRES_PASSWORD"
psql --set ON_ERROR_STOP=1 --quiet --host postgres --username litellm --dbname postgres \
  --set name="$NAME" --set password="$PASSWORD" <<'SQL'
SELECT format('CREATE USER %I', :'name')
  WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = :'name') \gexec
ALTER USER :"name" PASSWORD :'password';
-- Privacy: a statement in the logs can carry content.
ALTER USER :"name" SET log_min_messages = 'fatal';
ALTER USER :"name" SET log_min_error_statement = 'panic';
SELECT format('CREATE DATABASE %I OWNER %I', :'name', :'name')
  WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = :'name') \gexec
REVOKE CONNECT ON DATABASE :"name" FROM PUBLIC;
SQL
