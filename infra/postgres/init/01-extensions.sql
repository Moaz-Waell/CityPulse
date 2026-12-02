-- CityPulse extensions (P0-01, R3). Runs once after 00-dbs-roles.sh, as the admin role.
-- PostGIS only in citypulse_db (CLAUDE.md §2); pgcrypto in both (gen_random_uuid() is built in
-- since PG13, pgcrypto adds digest/hmac helpers).
\set ON_ERROR_STOP on

\connect citypulse_db
CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS pgcrypto;

\connect identity_db
CREATE EXTENSION IF NOT EXISTS pgcrypto;
