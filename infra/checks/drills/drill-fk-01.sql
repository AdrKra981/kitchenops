-- FK & constraints drill #1 (2026-11-02). Synthetic data must be imported (import-synthetic.sql).
-- Predict result AND mechanism (RLS / FK / UNIQUE / EXCLUDE / NOT NULL / none) for each D before running.
-- Run as admin:  psql -U kitchenops_admin -d kitchenops -f /checks/drills/drill-fk-01.sql
-- Ids are captured as admin first: as kitchenops_app, RLS would hide the other tenant's rows and a
-- subquery would return NULL - and a NULL in a FK column skips the FK check (a false pass).

SELECT id AS harbour      FROM tenants      WHERE name = 'Harbour Bistro Group' \gset
SELECT id AS malta        FROM tenants      WHERE name = 'Malta Eateries' \gset
SELECT id AS dublin       FROM restaurants  WHERE name = 'Dublin Docks' \gset
SELECT id AS galway       FROM restaurants  WHERE name = 'Galway Bay' \gset
SELECT id AS valletta     FROM restaurants  WHERE name = 'Valletta Central' \gset
SELECT id AS salmon_bowl  FROM menu_items   WHERE name = 'Salmon bowl' \gset
SELECT id AS fish_chips   FROM menu_items   WHERE name = 'Fish and chips' \gset
SELECT id AS pasta_dish   FROM menu_items   WHERE name = 'Pasta dish' \gset
SELECT id AS salmon       FROM products     WHERE name = 'Salmon' AND tenant_id = :'harbour' \gset
SELECT id AS pasta        FROM products     WHERE name = 'Pasta' AND tenant_id = :'malta' \gset
SELECT id AS atlantic     FROM suppliers    WHERE name = 'Atlantic Sea Foods' \gset
SELECT id AS mcfarm       FROM suppliers    WHERE name = 'McFarm' \gset
SELECT id AS malta_dry    FROM suppliers    WHERE name = 'Malta Dry Goods' \gset

\echo '=== D1 Harbour: sale in Dublin of Fish and chips (a Galway dish)'
BEGIN; SET LOCAL ROLE kitchenops_app; SELECT set_config('app.tenant_id', :'harbour', true) \g /dev/null
INSERT INTO sales_daily (restaurant_id, menu_item_id, sale_date, quantity, revenue)
VALUES (:'dublin', :'fish_chips', '2026-07-01', 5, 77.50);
ROLLBACK;

\echo '=== D2 Harbour: sale in Valletta (Malta tenant) of Salmon bowl'
BEGIN; SET LOCAL ROLE kitchenops_app; SELECT set_config('app.tenant_id', :'harbour', true) \g /dev/null
INSERT INTO sales_daily (restaurant_id, menu_item_id, sale_date, quantity, revenue)
VALUES (:'valletta', :'salmon_bowl', '2026-07-01', 5, 92.50);
ROLLBACK;

\echo '=== D3 Harbour: recipe line putting Harbour salmon into Malta Pasta dish'
BEGIN; SET LOCAL ROLE kitchenops_app; SELECT set_config('app.tenant_id', :'harbour', true) \g /dev/null
INSERT INTO recipe_lines (menu_item_id, product_id, quantity)
VALUES (:'pasta_dish', :'salmon', 0.050);
ROLLBACK;

\echo '=== D4 Harbour: new dish "salmon BOWL" in Dublin'
BEGIN; SET LOCAL ROLE kitchenops_app; SELECT set_config('app.tenant_id', :'harbour', true) \g /dev/null
INSERT INTO menu_items (restaurant_id, name, price) VALUES (:'dublin', 'salmon BOWL', 19.00);
ROLLBACK;

\echo '=== D5 Harbour: new dish "Salmon bowl" in Galway'
BEGIN; SET LOCAL ROLE kitchenops_app; SELECT set_config('app.tenant_id', :'harbour', true) \g /dev/null
INSERT INTO menu_items (restaurant_id, name, price) VALUES (:'galway', 'Salmon bowl', 19.00);
ROLLBACK;

\echo '=== D6 Harbour: new salmon price at Atlantic from 2026-06-01, open-ended'
BEGIN; SET LOCAL ROLE kitchenops_app; SELECT set_config('app.tenant_id', :'harbour', true) \g /dev/null
INSERT INTO supplier_prices (supplier_id, product_id, currency, price, valid_from, valid_to)
VALUES (:'atlantic', :'salmon', 'EUR', 31.00, '2026-06-01', NULL);
ROLLBACK;

\echo '=== D7 Harbour: salmon price at McFarm from 2026-01-01, open-ended'
BEGIN; SET LOCAL ROLE kitchenops_app; SELECT set_config('app.tenant_id', :'harbour', true) \g /dev/null
INSERT INTO supplier_prices (supplier_id, product_id, currency, price, valid_from, valid_to)
VALUES (:'mcfarm', :'salmon', 'EUR', 20.00, '2026-01-01', NULL);
ROLLBACK;

\echo '=== D8 Harbour: two new suppliers, both without a VAT number'
BEGIN; SET LOCAL ROLE kitchenops_app; SELECT set_config('app.tenant_id', :'harbour', true) \g /dev/null
INSERT INTO suppliers (name, country_code, vat_number) VALUES ('Local Farmer 1', 'IE', NULL);
INSERT INTO suppliers (name, country_code, vat_number) VALUES ('Local Farmer 2', 'IE', NULL);
ROLLBACK;

\echo '=== D9 Harbour session: price row declared as Malta (tenant_id = Malta, Malta supplier and product)'
BEGIN; SET LOCAL ROLE kitchenops_app; SELECT set_config('app.tenant_id', :'harbour', true) \g /dev/null
INSERT INTO supplier_prices (tenant_id, supplier_id, product_id, currency, price, valid_from, valid_to)
VALUES (:'malta', :'malta_dry', :'pasta', 'EUR', 2.50, '2026-07-01', NULL);
ROLLBACK;
