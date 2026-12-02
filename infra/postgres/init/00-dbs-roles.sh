#!/usr/bin/env bash
# CityPulse PostgreSQL bootstrap (P0-01, R3) - runs once, on the first start of an empty
# pgdata volume (docker-entrypoint-initdb.d), as the admin role ($POSTGRES_USER).
#
# Creates: databases identity_db, citypulse_db; logins identity_svc, civic_svc, emergency_svc
# (SELECT only), emergency_archive; schemas civic, emergency (owned by the admin role, because
# Alembic migrations run as admin); grants + default privileges so tables created later by the
# admin get the same grants. Tables themselves come from Alembic (P1-01).
#
# Passwords are read from /run/secrets/<login>_password and passed to psql as variables
# (never on the command line, never echoed). Re-running is safe (create-if-missing).
set -euo pipefail

SECRETS_DIR="${SECRETS_DIR:-/run/secrets}"
ADMIN="${POSTGRES_USER:-postgres}"

read_secret() {
  local f="$SECRETS_DIR/$1"
  if [ ! -s "$f" ]; then
    echo "00-dbs-roles: missing secret file $1 (run: make keys)" >&2
    exit 1
  fi
  # strip a trailing newline if an editor added one
  tr -d '\r\n' < "$f"
}

psql_admin() {
  psql -v ON_ERROR_STOP=1 --no-psqlrc --quiet --username "$ADMIN" "$@"
}

echo "00-dbs-roles: creating logins"
psql_admin --dbname postgres \
  -v identity_pw="$(read_secret identity_svc_password)" \
  -v civic_pw="$(read_secret civic_svc_password)" \
  -v emergency_pw="$(read_secret emergency_svc_password)" \
  -v archive_pw="$(read_secret emergency_archive_password)" <<'SQL'
-- create-if-missing, then (re)set the password from the secret file
SELECT format('CREATE ROLE %I LOGIN', r)
FROM unnest(ARRAY['identity_svc','civic_svc','emergency_svc','emergency_archive']) AS r
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = r)
\gexec
ALTER ROLE identity_svc      LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD :'identity_pw';
ALTER ROLE civic_svc         LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD :'civic_pw';
ALTER ROLE emergency_svc     LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD :'emergency_pw';
ALTER ROLE emergency_archive LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD :'archive_pw';

SELECT format('CREATE DATABASE %I OWNER %I', d, current_user)
FROM unnest(ARRAY['identity_db','citypulse_db']) AS d
WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = d)
\gexec

-- only the owning logins may connect
REVOKE ALL ON DATABASE identity_db  FROM PUBLIC;
REVOKE ALL ON DATABASE citypulse_db FROM PUBLIC;
GRANT CONNECT, TEMPORARY ON DATABASE identity_db  TO identity_svc;
GRANT CONNECT, TEMPORARY ON DATABASE citypulse_db TO civic_svc, emergency_svc, emergency_archive;
SQL

echo "00-dbs-roles: identity_db grants"
psql_admin --dbname identity_db <<'SQL'
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO identity_svc;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO identity_svc;
GRANT USAGE, SELECT, UPDATE ON ALL SEQUENCES IN SCHEMA public TO identity_svc;
ALTER DEFAULT PRIVILEGES FOR ROLE CURRENT_USER IN SCHEMA public
  GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO identity_svc;
ALTER DEFAULT PRIVILEGES FOR ROLE CURRENT_USER IN SCHEMA public
  GRANT USAGE, SELECT, UPDATE ON SEQUENCES TO identity_svc;
ALTER ROLE identity_svc IN DATABASE identity_db SET search_path = public;
SQL

echo "00-dbs-roles: citypulse_db schemas and grants"
psql_admin --dbname citypulse_db <<'SQL'
REVOKE CREATE ON SCHEMA public FROM PUBLIC;   -- PostGIS lives in public; nobody but admin creates there
CREATE SCHEMA IF NOT EXISTS civic     AUTHORIZATION CURRENT_USER;
CREATE SCHEMA IF NOT EXISTS emergency AUTHORIZATION CURRENT_USER;
REVOKE ALL ON SCHEMA civic, emergency FROM PUBLIC;

-- civic: civic service + worker.civic (DML, no DDL)
GRANT USAGE ON SCHEMA civic TO civic_svc;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA civic TO civic_svc;
GRANT USAGE, SELECT, UPDATE ON ALL SEQUENCES IN SCHEMA civic TO civic_svc;
ALTER DEFAULT PRIVILEGES FOR ROLE CURRENT_USER IN SCHEMA civic
  GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO civic_svc;
ALTER DEFAULT PRIVILEGES FOR ROLE CURRENT_USER IN SCHEMA civic
  GRANT USAGE, SELECT, UPDATE ON SEQUENCES TO civic_svc;

-- emergency: emergency service = SELECT only (D4-6, D8-5); also for future tables
GRANT USAGE ON SCHEMA emergency TO emergency_svc;
GRANT SELECT ON ALL TABLES IN SCHEMA emergency TO emergency_svc;
ALTER DEFAULT PRIVILEGES FOR ROLE CURRENT_USER IN SCHEMA emergency
  GRANT SELECT ON TABLES TO emergency_svc;

-- emergency: archive consumer + 90-day purge timer = read/write (DML, no DDL)
GRANT USAGE ON SCHEMA emergency TO emergency_archive;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA emergency TO emergency_archive;
GRANT USAGE, SELECT, UPDATE ON ALL SEQUENCES IN SCHEMA emergency TO emergency_archive;
ALTER DEFAULT PRIVILEGES FOR ROLE CURRENT_USER IN SCHEMA emergency
  GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO emergency_archive;
ALTER DEFAULT PRIVILEGES FOR ROLE CURRENT_USER IN SCHEMA emergency
  GRANT USAGE, SELECT, UPDATE ON SEQUENCES TO emergency_archive;

ALTER ROLE civic_svc         IN DATABASE citypulse_db SET search_path = civic, public;
ALTER ROLE emergency_svc     IN DATABASE citypulse_db SET search_path = emergency, public;
ALTER ROLE emergency_archive IN DATABASE citypulse_db SET search_path = emergency, public;
SQL

echo "00-dbs-roles: done"
