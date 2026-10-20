
\echo '--- V1: ai_readonly, tenant A, SELECT from view'
BEGIN;
SET LOCAL ROLE ai_readonly;
SELECT set_config('app.tenant_id', '00000000-0000-0000-0000-00000000000a', true);
SELECT * FROM v_stock_levels;
ROLLBACK;

\echo '--- V2: ai_readonly, without tenant'
BEGIN;
SET LOCAL ROLE ai_readonly;
SELECT * FROM v_stock_levels;
ROLLBACK;

\echo '--- V3: ai_readonly, stock table directly'
BEGIN;
SET LOCAL ROLE ai_readonly;
SELECT * FROM stock;
ROLLBACK;

\echo '--- V4: ai_readonly, INSERT INTO v_stock_levels'
BEGIN;
SET LOCAL ROLE ai_readonly;
INSERT INTO v_stock_levels (restaurant_id, product_id, current_stock) VALUES
    ('00000000-0000-0000-0000-00000000000c', '00000000-0000-0000-0000-0000000000a1', 10);
ROLLBACK;

\echo '--- V5a: kitchenops_app, tenant A, SELECT into v_stock_levels'
BEGIN;
SET LOCAL ROLE kitchenops_app;
SET LOCAL "app.tenant_id" = '00000000-0000-0000-0000-00000000000a';
SELECT * FROM v_stock_levels;
ROLLBACK;

\echo '--- V5b: kitchenops_app, tenant A, INSERT into v_stock_levels'
BEGIN;
SET LOCAL ROLE kitchenops_app;
SET LOCAL "app.tenant_id" = '00000000-0000-0000-0000-00000000000a';
INSERT INTO v_stock_levels (restaurant_id, product_id) VALUES (
    '00000000-0000-0000-0000-00000000000c', '00000000-0000-0000-0000-0000000000a1'
);
ROLLBACK;

\echo '--- V6: ai_readonly, tenant B, select from v_stock_levels'
BEGIN;
SET LOCAL ROLE ai_readonly;
SELECT set_config('app.tenant_id', '00000000-0000-0000-0000-00000000000b', true);
SELECT * FROM v_stock_levels;
ROLLBACK;

\echo '--- V7a: NO FORCE on stock only'
BEGIN;
SET LOCAL ROLE kitchenops_migrator;
ALTER TABLE stock NO FORCE ROW LEVEL SECURITY;
SET LOCAL ROLE ai_readonly;
SELECT set_config('app.tenant_id', '00000000-0000-0000-0000-00000000000a', true);
SELECT * FROM v_stock_levels;
ROLLBACK;


\echo '--- V7b: NO FORCE on all four tables'
BEGIN;
SET LOCAL ROLE kitchenops_migrator;
ALTER TABLE stock       NO FORCE ROW LEVEL SECURITY;
ALTER TABLE products    NO FORCE ROW LEVEL SECURITY;
ALTER TABLE restaurants NO FORCE ROW LEVEL SECURITY;
ALTER TABLE tenants     NO FORCE ROW LEVEL SECURITY;
SET LOCAL ROLE ai_readonly;
SELECT set_config('app.tenant_id', '00000000-0000-0000-0000-00000000000a', true);
SELECT * FROM v_stock_levels;
ROLLBACK;

\echo '--- Control: FORCE restored'
SELECT relname, relforcerowsecurity FROM pg_class
WHERE relname IN ('stock','products','restaurants','tenants');