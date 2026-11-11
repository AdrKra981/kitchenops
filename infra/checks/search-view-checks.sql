SELECT id AS harbour FROM tenants WHERE name = 'Harbour Bistro Group' \gset
SELECT id AS malta   FROM tenants WHERE name = 'Malta Eateries' \gset

BEGIN;

SET LOCAL ROLE kitchenops_app;
SELECT set_config('app.tenant_id', :'harbour', true) \g /dev/null
INSERT INTO documents (scope, title) VALUES ('tenant', 'Harbour allergen procedure test') RETURNING id AS harbour_doc \gset
RESET ROLE;

SET LOCAL ROLE kitchenops_app;
SELECT set_config('app.tenant_id', :'harbour', true) \g /dev/null
INSERT INTO document_chunks (document_id, chunk_index, content, embedding)
VALUES (:'harbour_doc', 0, 'Harbour: allergen matrix is checked every Monday by the head chef.', array_fill(0.02::real, ARRAY[1024])::vector);
RESET ROLE;

\echo '--- SV1a: ai_readonly, tenant Malta -> tylko eu, bez dokumentu Harbour'
SET LOCAL ROLE ai_readonly;
SELECT set_config('app.tenant_id', :'malta', true) \g /dev/null
SELECT scope, title FROM v_document_chunks_search;

\echo '--- SV1b: ai_readonly, tenant Harbour -> eu + dokument Harbour (kontrola pozytywna)'
SELECT set_config('app.tenant_id', :'harbour', true) \g /dev/null
SELECT scope, title FROM v_document_chunks_search;


\echo '--- SV2: ai_readonly czyta tabelę bezpośrednio -> permission denied'
SELECT count(*) FROM document_chunks;

ROLLBACK;