-- Run with psql inside the PostgreSQL container, where /data is mounted.
\set ON_ERROR_STOP on

BEGIN;
SET LOCAL ROLE 'kitchenops_seeder';
\copy tenants (id, name, default_country_code) FROM '/data/tenants.csv' WITH (FORMAT csv, HEADER MATCH)
\copy restaurants (id, tenant_id, name, country_code) FROM '/data/restaurants.csv' WITH (FORMAT csv, HEADER MATCH)
\copy products (id, tenant_id, name, unit) FROM '/data/products.csv' WITH (FORMAT csv, HEADER MATCH)
\copy suppliers (id, tenant_id, name, country_code, vat_number, order_email) FROM '/data/suppliers.csv' WITH (FORMAT csv, HEADER MATCH)
\copy supplier_prices (id, tenant_id, supplier_id, product_id, currency, price, valid_from, valid_to) FROM '/data/supplier_prices.csv' WITH (FORMAT csv, HEADER MATCH)
\copy menu_items (id, tenant_id, restaurant_id, name, price) FROM '/data/menu_items.csv' WITH (FORMAT csv, HEADER MATCH)
\copy recipe_lines (id, tenant_id, menu_item_id, product_id, quantity) FROM '/data/recipe_lines.csv' WITH (FORMAT csv, HEADER MATCH)
\copy sales_daily (id, tenant_id, restaurant_id, menu_item_id, sale_date, quantity, revenue) FROM '/data/sales_daily.csv' WITH (FORMAT csv, HEADER MATCH)
COMMIT;
