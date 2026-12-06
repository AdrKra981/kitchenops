-- Boundaries of kitchenops_agent (LangGraph checkpoints in schema ai).
-- Run as admin, without ON_ERROR_STOP (AG3 and AG4 must fail):
--   docker compose -f infra/docker-compose.yml exec postgres psql -U kitchenops_admin -d kitchenops -f /checks/agent-role-checks.sql
-- Each check runs in its own transaction, so an expected error does not affect the next one.

\echo '--- AG1: role-level search_path of kitchenops_agent is ai (expected: {search_path=ai})'
-- SET ROLE does not apply role-level settings (they apply at login), so read them from the catalog.
SELECT rolconfig FROM pg_roles WHERE rolname = 'kitchenops_agent';

\echo '--- AG2: kitchenops_agent may create and drop its own tables in schema ai (expected: CREATE TABLE, ROLLBACK)'
BEGIN;
SET LOCAL ROLE kitchenops_agent;
CREATE TABLE ai.agent_role_check_probe (id int);
ROLLBACK;

\echo '--- AG3: kitchenops_agent reads domain table -> ERROR: permission denied for schema public'
BEGIN;
SET LOCAL ROLE kitchenops_agent;
SELECT * FROM public.suppliers LIMIT 1;
ROLLBACK;

\echo '--- AG4: ai_readonly reads checkpoints -> ERROR: permission denied for schema ai'
BEGIN;
SET LOCAL ROLE ai_readonly;
SELECT * FROM ai.checkpoints LIMIT 1;
ROLLBACK;
