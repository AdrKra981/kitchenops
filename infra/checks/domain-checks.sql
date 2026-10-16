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