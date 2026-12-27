#!/bin/sh
# Runs once, when the data directory is created: a user and a database for each
# component other than LiteLLM, which owns the default ones.
set -eu

psql --set ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname postgres \
  --set password="$KEYCLOAK_DB_PASSWORD" <<'SQL'
CREATE USER keycloak PASSWORD :'password';
CREATE DATABASE keycloak OWNER keycloak;
REVOKE CONNECT ON DATABASE keycloak FROM PUBLIC;
SQL
