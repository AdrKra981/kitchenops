BEGIN;
SET ROLE kitchenops_app;
SELECT * FROM restaurants;
ROLLBACK;

BEGIN;
SET ROLE kitchenops_app;
SET LOCAL "app.tenant_id" = '00000000-0000-0000-0000-00000000000a';
SELECT * FROM tenants;
ROLLBACK;

BEGIN;
SET ROLE kitchenops_app;
SET LOCAL "app.tenant_id" = '00000000-0000-0000-0000-00000000000a';
INSERT INTO restaurants (name, country_code) VALUES ('New A', 'IE') RETURNING tenant_id;
ROLLBACK;

BEGIN;
SET ROLE kitchenops_app;
SET LOCAL "app.tenant_id" = '00000000-0000-0000-0000-00000000000a';
INSERT INTO restaurants (tenant_id, name, country_code) VALUES ('00000000-0000-0000-0000-00000000000b', 'New B', 'MT');
ROLLBACK;

\echo '=== S1 ==='
BEGIN;
SET LOCAL ROLE kitchenops_app;
SET LOCAL "app.tenant_id" = '00000000-0000-0000-0000-00000000000a';
INSERT INTO stock (restaurant_id, product_id, quantity) VALUES ('00000000-0000-0000-0000-00000000000e', '00000000-0000-0000-0000-0000000000a1', 10);
COMMIT;

\echo '=== S2 ==='
BEGIN;
SET LOCAL ROLE kitchenops_app;
SET LOCAL "app.tenant_id" = '00000000-0000-0000-0000-00000000000a';
SELECT * FROM stock;
COMMIT;

\echo '=== S3 ==='
BEGIN;
SET LOCAL ROLE kitchenops_app;
SET LOCAL "app.tenant_id" = '00000000-0000-0000-0000-00000000000b';
SELECT * FROM stock;
COMMIT;

\echo '=== S4 ==='
BEGIN;
SET LOCAL ROLE kitchenops_app;
SET LOCAL "app.tenant_id" = '00000000-0000-0000-0000-00000000000a';
INSERT INTO stock (restaurant_id, product_id, quantity) VALUES ('00000000-0000-0000-0000-0000000000ff', '00000000-0000-0000-0000-0000000000a1', 10);
ROLLBACK;

\echo '=== cleanup ==='
SET ROLE kitchenops_seeder;
DELETE FROM stock
WHERE restaurant_id = '00000000-0000-0000-0000-00000000000e'
  AND product_id    = '00000000-0000-0000-0000-0000000000a1';
RESET ROLE;
