#!/bin/bash
# The database of the container of the services (compose.yaml), made the first time that its PostgreSQL starts: its user, with no power
# over the server, and the extensions that a service asks in its manifest (database_extensions), which only the administrator makes.
set -euo pipefail
[[ -n "${POSTGRES_PASSWORD:-}" ]] || { echo "SERVICES_DATABASE_PASSWORD is empty" >&2; exit 1; }
psql -q -v ON_ERROR_STOP=1 -v pw="$POSTGRES_PASSWORD" <<'SQL'
CREATE ROLE services WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD :'pw';
CREATE DATABASE services OWNER services;
REVOKE CONNECT ON DATABASE services FROM PUBLIC;
\connect services
CREATE EXTENSION vector;
SQL
