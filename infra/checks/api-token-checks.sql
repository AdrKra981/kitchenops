-- Boundaries of api_tokens (ADR-015: personal access tokens for the MCP server).
-- Run as admin after migrations and domain-fixtures.sql, without ON_ERROR_STOP (several checks must fail):
--   docker compose -f infra/docker-compose.yml exec postgres psql -U kitchenops_admin -d kitchenops -P pager=off -f /checks/api-token-checks.sql
-- Each check runs in its own rolled-back transaction as kitchenops_app (tenant A = ...0a, user ...d1).
-- -P pager=off: without it psql may open a pager on a wide result and keep that check's transaction open, blocking the next run.

\set tenant_a '00000000-0000-0000-0000-00000000000a'
\set tenant_b '00000000-0000-0000-0000-00000000000b'
\set user_a '00000000-0000-0000-0000-0000000000d1'

\echo '--- AT1: app inserts a token for its own user (expected: INSERT 0 1)'
BEGIN;
SET LOCAL ROLE kitchenops_app;
SELECT set_config('app.tenant_id', :'tenant_a', true);
INSERT INTO api_tokens (user_id, name, token_prefix, token_hash, scopes, expires_at)
VALUES (:'user_a', 'check', 'kops_at1', encode(sha256('kops_at1'::bytea), 'hex'), ARRAY['stock:read'], now() + interval '30 days');
ROLLBACK;

\echo '--- AT2: scope orders:approve -> ERROR: violates check constraint "api_tokens_scopes_check"'
BEGIN;
SET LOCAL ROLE kitchenops_app;
SELECT set_config('app.tenant_id', :'tenant_a', true);
INSERT INTO api_tokens (user_id, name, token_prefix, token_hash, scopes, expires_at)
VALUES (:'user_a', 'check', 'kops_at2', encode(sha256('kops_at2'::bytea), 'hex'), ARRAY['stock:read', 'orders:approve'], now() + interval '30 days');
ROLLBACK;

\echo '--- AT3: empty scopes -> ERROR: violates check constraint "api_tokens_scopes_check"'
BEGIN;
SET LOCAL ROLE kitchenops_app;
SELECT set_config('app.tenant_id', :'tenant_a', true);
INSERT INTO api_tokens (user_id, name, token_prefix, token_hash, scopes, expires_at)
VALUES (:'user_a', 'check', 'kops_at3', encode(sha256('kops_at3'::bytea), 'hex'), ARRAY[]::text[], now() + interval '30 days');
ROLLBACK;

\echo '--- AT4: lifetime above 90 days -> ERROR: violates check constraint "api_tokens_expires_at_check"'
BEGIN;
SET LOCAL ROLE kitchenops_app;
SELECT set_config('app.tenant_id', :'tenant_a', true);
INSERT INTO api_tokens (user_id, name, token_prefix, token_hash, scopes, expires_at)
VALUES (:'user_a', 'check', 'kops_at4', encode(sha256('kops_at4'::bytea), 'hex'), ARRAY['stock:read'], now() + interval '91 days');
ROLLBACK;

\echo '--- AT5: hash that is not 64 lowercase hex chars -> ERROR: violates check constraint "api_tokens_token_hash_check"'
BEGIN;
SET LOCAL ROLE kitchenops_app;
SELECT set_config('app.tenant_id', :'tenant_a', true);
INSERT INTO api_tokens (user_id, name, token_prefix, token_hash, scopes, expires_at)
VALUES (:'user_a', 'check', 'kops_at5', upper(encode(sha256('kops_at5'::bytea), 'hex')), ARRAY['stock:read'], now() + interval '30 days');
ROLLBACK;

\echo '--- AT6: tenant B does not see tenant A tokens (expected: 0)'
BEGIN;
SET LOCAL ROLE kitchenops_app;
SELECT set_config('app.tenant_id', :'tenant_a', true);
INSERT INTO api_tokens (user_id, name, token_prefix, token_hash, scopes, expires_at)
VALUES (:'user_a', 'check', 'kops_at6', encode(sha256('kops_at6'::bytea), 'hex'), ARRAY['stock:read'], now() + interval '30 days');
SELECT set_config('app.tenant_id', :'tenant_b', true);
SELECT count(*) AS visible_to_tenant_b FROM api_tokens WHERE token_prefix = 'kops_at6';
ROLLBACK;

\echo '--- AT7: lookup without tenant finds the token, revoked ones included (expected: 1 row, revoked_at not null)'
BEGIN;
SET LOCAL ROLE kitchenops_app;
SELECT set_config('app.tenant_id', :'tenant_a', true);
INSERT INTO api_tokens (user_id, name, token_prefix, token_hash, scopes, expires_at, revoked_at)
VALUES (:'user_a', 'check', 'kops_at7', encode(sha256('kops_at7'::bytea), 'hex'), ARRAY['stock:read'], now() + interval '30 days', now());
SELECT set_config('app.tenant_id', '', true);
SELECT tenant_id, user_id, scopes, revoked_at IS NOT NULL AS revoked
FROM auth_find_api_token(encode(sha256('kops_at7'::bytea), 'hex'));
ROLLBACK;

\echo '--- AT8: unknown or malformed hash finds nothing (expected: 0 and 0)'
BEGIN;
SET LOCAL ROLE kitchenops_app;
SELECT count(*) AS unknown FROM auth_find_api_token(encode(sha256('kops_nope'::bytea), 'hex'));
SELECT count(*) AS malformed FROM auth_find_api_token('short');
ROLLBACK;

\echo '--- AT9: app may revoke and mark use (expected: UPDATE 1)'
BEGIN;
SET LOCAL ROLE kitchenops_app;
SELECT set_config('app.tenant_id', :'tenant_a', true);
INSERT INTO api_tokens (user_id, name, token_prefix, token_hash, scopes, expires_at)
VALUES (:'user_a', 'check', 'kops_at9', encode(sha256('kops_at9'::bytea), 'hex'), ARRAY['stock:read'], now() + interval '30 days');
UPDATE api_tokens SET revoked_at = now(), last_used_at = now(), updated_at = now() WHERE token_prefix = 'kops_at9';
ROLLBACK;

\echo '--- AT10: app extends lifetime or widens scopes -> ERROR: permission denied for table api_tokens'
BEGIN;
SET LOCAL ROLE kitchenops_app;
SELECT set_config('app.tenant_id', :'tenant_a', true);
INSERT INTO api_tokens (user_id, name, token_prefix, token_hash, scopes, expires_at)
VALUES (:'user_a', 'check', 'kops_a10', encode(sha256('kops_a10'::bytea), 'hex'), ARRAY['stock:read'], now() + interval '30 days');
UPDATE api_tokens SET expires_at = now() + interval '80 days', created_at = now() + interval '60 days' WHERE token_prefix = 'kops_a10';
ROLLBACK;

\echo '--- AT11: app deletes a token instead of revoking -> ERROR: permission denied for table api_tokens'
BEGIN;
SET LOCAL ROLE kitchenops_app;
SELECT set_config('app.tenant_id', :'tenant_a', true);
DELETE FROM api_tokens WHERE false;
ROLLBACK;

\echo '--- AT12: kitchenops_auth reads token names -> ERROR: permission denied for table api_tokens'
BEGIN;
SET LOCAL ROLE kitchenops_auth;
SELECT name FROM api_tokens LIMIT 1;
ROLLBACK;
