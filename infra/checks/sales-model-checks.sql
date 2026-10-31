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


\echo '=== SP1 The date range overlaps ==='
BEGIN;
SET LOCAL ROLE kitchenops_app;
SET LOCAL "app.tenant_id" = '00000000-0000-0000-0000-00000000000a';
INSERT INTO supplier_prices (supplier_id, product_id, price, currency, valid_from, valid_to) VALUES ('00000000-0000-0000-0000-0000000000a2', '00000000-0000-0000-0000-0000000000a1', 10, 'EUR', '2026-03-01', '2026-04-01');
INSERT INTO supplier_prices (supplier_id, product_id, price, currency, valid_from, valid_to) VALUES ('00000000-0000-0000-0000-0000000000a2', '00000000-0000-0000-0000-0000000000a1', 11, 'EUR', '2026-03-15', '2026-05-01');
ROLLBACK;

\echo '=== SP2 adjacent periods, second open-ended ==='
BEGIN;
SET LOCAL ROLE kitchenops_app;
SET LOCAL "app.tenant_id" = '00000000-0000-0000-0000-00000000000a';
INSERT INTO supplier_prices (supplier_id, product_id, price, currency, valid_from, valid_to) VALUES ('00000000-0000-0000-0000-0000000000a2', '00000000-0000-0000-0000-0000000000a1', 10, 'EUR', '2026-03-01', '2026-04-01');
INSERT INTO supplier_prices (supplier_id, product_id, price, currency, valid_from, valid_to) VALUES ('00000000-0000-0000-0000-0000000000a2', '00000000-0000-0000-0000-0000000000a1', 11, 'EUR', '2026-04-01', null);
ROLLBACK;

\echo '=== SP3 two prices with valid_to null ==='
BEGIN;
SET LOCAL ROLE kitchenops_app;
SET LOCAL "app.tenant_id" = '00000000-0000-0000-0000-00000000000a';
INSERT INTO supplier_prices (supplier_id, product_id, price, currency, valid_from, valid_to) VALUES ('00000000-0000-0000-0000-0000000000a2', '00000000-0000-0000-0000-0000000000a1', 10, 'EUR', '2026-03-01', null);
INSERT INTO supplier_prices (supplier_id, product_id, price, currency, valid_from, valid_to) VALUES ('00000000-0000-0000-0000-0000000000a2', '00000000-0000-0000-0000-0000000000a1', 11, 'EUR', '2026-06-01', null);
ROLLBACK;

\echo '=== SP4 price tenant A to tenant B supplier =='
BEGIN;
SET LOCAL ROLE kitchenops_app;
SET LOCAL "app.tenant_id" = '00000000-0000-0000-0000-00000000000a';
INSERT INTO supplier_prices (supplier_id, product_id, price, currency, valid_from, valid_to) VALUES ('00000000-0000-0000-0000-0000000000b2', '00000000-0000-0000-0000-0000000000a1', 10, 'EUR', '2026-03-01', null);
ROLLBACK;

\echo '=== SP4b control: supplier id that does not exist ==='
BEGIN;
SET LOCAL ROLE kitchenops_app;
SET LOCAL "app.tenant_id" = '00000000-0000-0000-0000-00000000000a';
INSERT INTO supplier_prices (supplier_id, product_id, currency, price, valid_from, valid_to)
VALUES ('00000000-0000-0000-0000-0000000000f9', '00000000-0000-0000-0000-0000000000a1', 'EUR', 10, '2026-03-01', null);
ROLLBACK;





