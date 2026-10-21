\echo '--- A1: kitchenops_app without tenant SELECT * FROM auth_find_user("chef@tenant-a.example.com")'
BEGIN;
SET LOCAL ROLE kitchenops_app;
SELECT * FROM auth_find_user('chef@tenant-a.example.com');
ROLLBACK;

\echo '--- A2: kitchenops_app without tenant SELECT * FROM auth_find_user("CHEF@Tenant-A.example.com")'
BEGIN;
SET LOCAL ROLE kitchenops_app;
SELECT * FROM auth_find_user('CHEF@Tenant-A.example.com');
ROLLBACK;
\echo '--- A3: kitchenops_app without tenant SELECT * FROM users'
BEGIN;
SET LOCAL ROLE kitchenops_app;
SELECT * FROM users;
ROLLBACK;
\echo '--- A4: kitchenops_app with tenant A SELECT * FROM users'
BEGIN;
SET LOCAL ROLE kitchenops_app;
SET LOCAL "app.tenant_id" = '00000000-0000-0000-0000-00000000000a';
SELECT * FROM users;
ROLLBACK;
\echo '--- A5: ai_readonly SELECT * FROM auth_find_user("chef@tenant-a.example.com")'
BEGIN;
SET LOCAL ROLE ai_readonly;
SELECT * FROM auth_find_user('chef@tenant-a.example.com');
ROLLBACK;
\echo '--- A6: kitchenops_app tenant B INSERT INTO users (name, email, password) VALUES ("X", "Chef@Tenant-A.example.com", "x")'
BEGIN;
SET LOCAL ROLE kitchenops_app;
SET LOCAL "app.tenant_id" = '00000000-0000-0000-0000-00000000000b';
INSERT INTO users (name, email, password) VALUES ('X', 'Chef@Tenant-A.example.com', 'x');
ROLLBACK;

\echo '--- A7: admin SELECT proowner::regrole, prosecdef, proconfig FROM pg_proc WHERE proname = "auth_find_user"'
SELECT proowner::regrole, prosecdef, proconfig FROM pg_proc WHERE proname = 'auth_find_user';