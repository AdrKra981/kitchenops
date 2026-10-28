\echo '=== SU1 wrong vat_number format ==='
BEGIN;
SET LOCAL ROLE kitchenops_app;
SET LOCAL "app.tenant_id" = '00000000-0000-0000-0000-00000000000a';
INSERT INTO suppliers (name, country_code, vat_number) VALUES ('Supplier 1', 'MT', 'ie 1234567x');
ROLLBACK;

\echo '=== SU2 same name two diffrent vat_number ==='
BEGIN;
SET LOCAL ROLE kitchenops_app;
SET LOCAL "app.tenant_id" = '00000000-0000-0000-0000-00000000000a';
INSERT INTO suppliers (name, country_code, vat_number) VALUES ('Supplier 2', 'MT', 'IE1234567X');
INSERT INTO suppliers (name, country_code, vat_number) VALUES ('Supplier 2', 'MT', 'IE1234567Y');
ROLLBACK;

\echo '=== SU3 correct format, two same vat_number ==='
BEGIN;
SET LOCAL ROLE kitchenops_app;
SET LOCAL "app.tenant_id" = '00000000-0000-0000-0000-00000000000a';
INSERT INTO suppliers (name, country_code, vat_number) VALUES ('Supplier 2', 'MT', 'IE1234567X');
INSERT INTO suppliers (name, country_code, vat_number) VALUES ('Supplier 3', 'MT', 'IE1234567X');
ROLLBACK;

\echo '=== SU4 correct format, same vat_number two diffrent tenants ==='
BEGIN;
SET LOCAL ROLE kitchenops_app;
SET LOCAL "app.tenant_id" = '00000000-0000-0000-0000-00000000000a';
INSERT INTO suppliers (name, country_code, vat_number) VALUES ('Supplier 2', 'MT', 'IE1234567X');
SET LOCAL "app.tenant_id" = '00000000-0000-0000-0000-00000000000b';
INSERT INTO suppliers (name, country_code, vat_number) VALUES ('Supplier 2', 'MT', 'IE1234567X');
SELECT name, vat_number FROM suppliers;
ROLLBACK;




