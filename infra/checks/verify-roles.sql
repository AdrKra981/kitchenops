-- Run: docker compose -f infra/docker-compose.yml exec postgres psql -U <POSTGRES_USER> -d <POSTGRES_DB> -f /checks/verify-roles.sql
-- Expected: only the admin is a superuser, only kitchenops_seeder has BYPASSRLS,
-- public is owned by kitchenops_migrator, extensions vector/unaccent/pg_trgm are installed.

\echo '== Roles =='
SELECT rolname, rolsuper AS superuser, rolbypassrls AS bypass_rls, rolcanlogin AS can_login
FROM pg_roles
WHERE rolname IN ('kitchenops_migrator', 'kitchenops_app', 'ai_readonly', 'kitchenops_seeder', 'kitchenops_auth')
   OR rolname = current_user
ORDER BY rolname;

\echo '== Extensions =='
SELECT extname, extversion FROM pg_extension WHERE extname <> 'plpgsql' ORDER BY extname;

\echo '== Owner of schema public =='
SELECT nspname AS schema, pg_get_userbyid(nspowner) AS owner
FROM pg_namespace WHERE nspname = 'public'; 

\echo '== Default privileges for new tables =='
\ddp
