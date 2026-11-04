-- Document layers (ADR-009): CHECK + RLS policies on documents. Run as admin:
--   psql -U kitchenops_admin -d kitchenops -f /checks/documents-checks.sql
-- One transaction with ON_ERROR_ROLLBACK: a failing statement is rolled back on its own
-- (psql wraps each statement in a savepoint), so later steps still see DOC1/DOC3. Everything is rolled back at the end.
\set ON_ERROR_ROLLBACK on

SELECT id AS harbour FROM tenants WHERE name = 'Harbour Bistro Group' \gset
SELECT id AS malta   FROM tenants WHERE name = 'Malta Eateries' \gset

BEGIN;

\echo '=== DOC1 seeder inserts an EU document without tenant_id'
SET LOCAL ROLE kitchenops_seeder;
INSERT INTO documents (scope, title) VALUES ('eu', 'Regulation (EU) No 1169/2011') RETURNING id AS eu_doc \gset
\echo '=== DOC3a seeder inserts a country document for IE'
INSERT INTO documents (scope, country_code, title) VALUES ('country', 'IE', 'FSAI allergen guidance (IE)');
RESET ROLE;

\echo '=== DOC2 + DOC3b Harbour (restaurants in IE) reads documents'
SET LOCAL ROLE kitchenops_app;
SELECT set_config('app.tenant_id', :'harbour', true) \g /dev/null
SELECT scope, country_code, title FROM documents ORDER BY scope, title;

\echo '=== DOC4a Harbour inserts its own tenant document'
INSERT INTO documents (scope, title) VALUES ('tenant', 'Harbour allergen procedure');

\echo '=== DOC5 Harbour inserts an EU document (tenant_id not given)'
INSERT INTO documents (scope, title) VALUES ('eu', 'Fake EU rule');

\echo '=== DOC6 Harbour updates the EU document title'
UPDATE documents SET title = 'hacked' WHERE id = :'eu_doc';

\echo '=== DOC7 Harbour deletes the EU document'
DELETE FROM documents WHERE id = :'eu_doc';

\echo '=== DOC3c + DOC4b Malta (restaurants in MT) reads documents'
SELECT set_config('app.tenant_id', :'malta', true) \g /dev/null
SELECT scope, country_code, title FROM documents ORDER BY scope, title;
RESET ROLE;

\echo '=== DOC8 seeder inserts a tenant document with tenant_id = NULL'
SET LOCAL ROLE kitchenops_seeder;
INSERT INTO documents (scope, title, tenant_id) VALUES ('tenant', 'Orphan document', NULL);
RESET ROLE;

\echo '=== Control (admin): EU document after DOC6/DOC7'
SELECT scope, title FROM documents WHERE id = :'eu_doc';

ROLLBACK;
