#!/usr/bin/env bash
# Runs once, as the superuser, when the data volume is empty.
# Creates one role per job, so Row Level Security actually applies to the apps.
#
#   role                 used by                          RLS
#   kitchenops_migrator  php artisan migrate (DDL)        owns tables; not used at runtime
#   kitchenops_app       Laravel at runtime               applies
#   ai_readonly          AI service (SELECT on views)     applies
#   kitchenops_seeder    CLI data import only             BYPASSRLS - never in a web process
#   kitchenops_agent     LangGraph checkpoints in schema ai only, no access to domain tables

set -euo pipefail

: "${MIGRATOR_DB_PASSWORD:?missing}"
: "${APP_DB_PASSWORD:?missing}"
: "${AI_DB_PASSWORD:?missing}"
: "${SEEDER_DB_PASSWORD:?missing}"
: "${AGENT_DB_PASSWORD:?missing}"

# Quoted heredoc: bash does not expand anything inside, psql substitutes :'var' and :"var" safely.
psql -v ON_ERROR_STOP=1 \
  --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
  -v db="$POSTGRES_DB" \
  -v migrator_pw="$MIGRATOR_DB_PASSWORD" \
  -v app_pw="$APP_DB_PASSWORD" \
  -v ai_pw="$AI_DB_PASSWORD" \
  -v seeder_pw="$SEEDER_DB_PASSWORD" \
  -v agent_pw="$AGENT_DB_PASSWORD" <<'SQL'

-- 1. Roles ------------------------------------------------------------------
CREATE ROLE kitchenops_migrator LOGIN PASSWORD :'migrator_pw'
  NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;

CREATE ROLE kitchenops_app LOGIN PASSWORD :'app_pw'
  NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;

CREATE ROLE ai_readonly LOGIN PASSWORD :'ai_pw'
  NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;

CREATE ROLE kitchenops_seeder LOGIN PASSWORD :'seeder_pw'
  NOSUPERUSER NOCREATEDB NOCREATEROLE BYPASSRLS;

-- kitchenops_auth owns auth_find_user() (NOLOGIN) SELECT policy on users only
CREATE ROLE kitchenops_auth NOLOGIN NOBYPASSRLS;
GRANT kitchenops_auth TO kitchenops_migrator;

CREATE ROLE kitchenops_agent LOGIN PASSWORD :'agent_pw'
  NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;

-- 2. Who may connect to the database ----------------------------------------
REVOKE ALL ON DATABASE :"db" FROM PUBLIC;
GRANT CONNECT, TEMPORARY ON DATABASE :"db"
  TO kitchenops_migrator, kitchenops_app, kitchenops_seeder;
GRANT CONNECT ON DATABASE :"db" TO ai_readonly;
GRANT CONNECT ON DATABASE :"db" TO kitchenops_agent;

-- 3. Schema public: the migrator owns it, everyone else may only use it ------
ALTER SCHEMA public OWNER TO kitchenops_migrator;
REVOKE ALL ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO kitchenops_app, ai_readonly, kitchenops_seeder;
GRANT USAGE, CREATE ON SCHEMA public TO kitchenops_auth;

-- 4. Privileges on tables the migrator creates later --------------------------
-- Without these, every new table would be invisible to the app until granted by hand.
ALTER DEFAULT PRIVILEGES FOR ROLE kitchenops_migrator IN SCHEMA public
  GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO kitchenops_app, kitchenops_seeder;

ALTER DEFAULT PRIVILEGES FOR ROLE kitchenops_migrator IN SCHEMA public
  GRANT USAGE, SELECT ON SEQUENCES TO kitchenops_app, kitchenops_seeder;


-- ai_readonly deliberately gets NO default privileges.
-- Migrations grant it SELECT on specific views only. Create those views as kitchenops_migrator
-- (never as the superuser) on tables with FORCE ROW LEVEL SECURITY: a view reads its tables
-- with the view owner's rights, so RLS is then enforced for the owner using the caller's
-- app.tenant_id. Do NOT add security_invoker = true here: it would require granting
-- ai_readonly SELECT on the base tables as well.

-- 5. Schema ai: LangGraph checkpoints, owned by kitchenops_agent
CREATE SCHEMA ai AUTHORIZATION kitchenops_agent;
ALTER ROLE kitchenops_agent SET search_path = ai;
SQL

echo "02-roles.sh: roles kitchenops_migrator, kitchenops_app, ai_readonly, kitchenops_seeder, kitchenops_auth, kitchenops_agent created"
