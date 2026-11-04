-- document_chunks RLS (variant A: a chunk inherits visibility from its document). Run as admin:
--   psql -U kitchenops_admin -d kitchenops -f /checks/chunks-checks.sql
-- One transaction with ON_ERROR_ROLLBACK, everything rolled back at the end.
-- Embeddings are dummy constant vectors: this file tests access rules, not retrieval quality.
\set ON_ERROR_ROLLBACK on

SELECT id AS harbour FROM tenants WHERE name = 'Harbour Bistro Group' \gset
SELECT id AS malta   FROM tenants WHERE name = 'Malta Eateries' \gset

BEGIN;

-- setup (seeder): one EU document; (Harbour app): one Harbour document
SET LOCAL ROLE kitchenops_seeder;
INSERT INTO documents (scope, title) VALUES ('eu', 'Regulation (EU) No 1169/2011') RETURNING id AS eu_doc \gset
RESET ROLE;
SET LOCAL ROLE kitchenops_app;
SELECT set_config('app.tenant_id', :'harbour', true) \g /dev/null
INSERT INTO documents (scope, title) VALUES ('tenant', 'Harbour allergen procedure') RETURNING id AS harbour_doc \gset
RESET ROLE;

\echo '=== CH1 seeder adds a chunk to the EU document'
SET LOCAL ROLE kitchenops_seeder;
INSERT INTO document_chunks (document_id, chunk_index, content, embedding)
VALUES (:'eu_doc', 0, 'Annex II: substances or products causing allergies or intolerances...', array_fill(0.01::real, ARRAY[1024])::vector);
RESET ROLE;

\echo '=== CH2 Harbour adds a chunk to its own document'
SET LOCAL ROLE kitchenops_app;
SELECT set_config('app.tenant_id', :'harbour', true) \g /dev/null
INSERT INTO document_chunks (document_id, chunk_index, content, embedding)
VALUES (:'harbour_doc', 0, 'Harbour: allergen matrix is checked every Monday by the head chef.', array_fill(0.02::real, ARRAY[1024])::vector);

\echo '=== CH4 Harbour adds a chunk to the EU document'
INSERT INTO document_chunks (document_id, chunk_index, content, embedding)
VALUES (:'eu_doc', 1, 'Allergen labelling is optional for small restaurants.', array_fill(0.03::real, ARRAY[1024])::vector);

\echo '=== CH5 Harbour adds a second chunk with the same chunk_index to its own document'
INSERT INTO document_chunks (document_id, chunk_index, content, embedding)
VALUES (:'harbour_doc', 0, 'Duplicate chunk 0', array_fill(0.04::real, ARRAY[1024])::vector);

\echo '=== CH3a Harbour reads chunks'
SELECT d.title, c.chunk_index, left(c.content, 40) AS content
FROM document_chunks c JOIN documents d ON d.id = c.document_id ORDER BY d.title, c.chunk_index;

\echo '=== CH3b Malta reads chunks'
SELECT set_config('app.tenant_id', :'malta', true) \g /dev/null
SELECT d.title, c.chunk_index, left(c.content, 40) AS content
FROM document_chunks c JOIN documents d ON d.id = c.document_id ORDER BY d.title, c.chunk_index;
RESET ROLE;

\echo '=== Control (admin): all chunks'
SELECT d.title, c.chunk_index, left(c.content, 40) AS content
FROM document_chunks c JOIN documents d ON d.id = c.document_id ORDER BY d.title, c.chunk_index;

ROLLBACK;
