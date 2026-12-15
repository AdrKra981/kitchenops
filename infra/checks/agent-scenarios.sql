-- Agent order scenarios for the evaluation suite (ADR-016).
-- One tenant per scenario, so offers and products never leak between scenarios.
-- Common run parameters: as_of = 2026-06-30, window_days = 28 (window = 2026-06-03..2026-06-30),
-- coverage_days = 7, currency = EUR. Expected results live in apps/ai/app/evals/agent_scenarios.py.
-- Run with psql inside the PostgreSQL container, where /checks is mounted.
\set ON_ERROR_STOP on

BEGIN;
SET LOCAL ROLE kitchenops_seeder;

-- The file is the single source of truth: drop previous scenario data, then insert it again.
CREATE TEMP TABLE scenario_tenants ON COMMIT DROP AS
    SELECT id FROM tenants WHERE name LIKE 'Agent Scenario %';

DELETE FROM purchase_order_lines WHERE tenant_id IN (SELECT id FROM scenario_tenants);
DELETE FROM purchase_orders WHERE tenant_id IN (SELECT id FROM scenario_tenants);
DELETE FROM sales_daily WHERE tenant_id IN (SELECT id FROM scenario_tenants);
DELETE FROM recipe_lines WHERE tenant_id IN (SELECT id FROM scenario_tenants);
DELETE FROM menu_items WHERE tenant_id IN (SELECT id FROM scenario_tenants);
DELETE FROM supplier_prices WHERE tenant_id IN (SELECT id FROM scenario_tenants);
DELETE FROM stock WHERE tenant_id IN (SELECT id FROM scenario_tenants);
DELETE FROM suppliers WHERE tenant_id IN (SELECT id FROM scenario_tenants);
DELETE FROM products WHERE tenant_id IN (SELECT id FROM scenario_tenants);
DELETE FROM restaurants WHERE tenant_id IN (SELECT id FROM scenario_tenants);
DELETE FROM tenants WHERE id IN (SELECT id FROM scenario_tenants);

-- ============================================================
-- Scenario 1: several products, two suppliers
-- Expected: awaiting_approval; Supplier A: salmon 14.000, cod 21.000; Supplier B: potatoes 35.000
-- ============================================================
INSERT INTO tenants (id, name, default_country_code) VALUES ('00000000-0000-0000-0001-000000000001', 'Agent Scenario 1', 'IE');
INSERT INTO restaurants (id, tenant_id, name, country_code) VALUES ('00000000-0000-0000-0001-000000000002', '00000000-0000-0000-0001-000000000001', 'Scenario 1 restaurant', 'IE');
INSERT INTO products (id, tenant_id, name, unit) VALUES
    ('00000000-0000-0000-0001-000000000101', '00000000-0000-0000-0001-000000000001', 'Salmon', 'kg'),
    ('00000000-0000-0000-0001-000000000102', '00000000-0000-0000-0001-000000000001', 'Cod', 'kg'),
    ('00000000-0000-0000-0001-000000000103', '00000000-0000-0000-0001-000000000001', 'Potatoes', 'kg');
INSERT INTO stock (id, tenant_id, restaurant_id, product_id, quantity) VALUES
    ('00000000-0000-0000-0001-000000000401', '00000000-0000-0000-0001-000000000001', '00000000-0000-0000-0001-000000000002', '00000000-0000-0000-0001-000000000101', 0),
    ('00000000-0000-0000-0001-000000000402', '00000000-0000-0000-0001-000000000001', '00000000-0000-0000-0001-000000000002', '00000000-0000-0000-0001-000000000102', 0),
    ('00000000-0000-0000-0001-000000000403', '00000000-0000-0000-0001-000000000001', '00000000-0000-0000-0001-000000000002', '00000000-0000-0000-0001-000000000103', 0);
INSERT INTO suppliers (id, tenant_id, name, country_code, archived_at) VALUES
    ('00000000-0000-0000-0001-000000000201', '00000000-0000-0000-0001-000000000001', 'Supplier A', 'IE', NULL),
    ('00000000-0000-0000-0001-000000000202', '00000000-0000-0000-0001-000000000001', 'Supplier B', 'IE', NULL);
INSERT INTO supplier_prices (id, tenant_id, supplier_id, product_id, currency, price, valid_from, valid_to) VALUES
    ('00000000-0000-0000-0001-000000000501', '00000000-0000-0000-0001-000000000001', '00000000-0000-0000-0001-000000000201', '00000000-0000-0000-0001-000000000101', 'EUR', 12.00, DATE '2026-06-01', NULL),
    ('00000000-0000-0000-0001-000000000502', '00000000-0000-0000-0001-000000000001', '00000000-0000-0000-0001-000000000201', '00000000-0000-0000-0001-000000000102', 'EUR', 9.00, DATE '2026-06-01', NULL),
    ('00000000-0000-0000-0001-000000000503', '00000000-0000-0000-0001-000000000001', '00000000-0000-0000-0001-000000000202', '00000000-0000-0000-0001-000000000103', 'EUR', 1.50, DATE '2026-06-01', NULL);
INSERT INTO menu_items (id, tenant_id, restaurant_id, name, price) VALUES
    ('00000000-0000-0000-0001-000000000301', '00000000-0000-0000-0001-000000000001', '00000000-0000-0000-0001-000000000002', 'Grilled salmon', 18.0),
    ('00000000-0000-0000-0001-000000000302', '00000000-0000-0000-0001-000000000001', '00000000-0000-0000-0001-000000000002', 'Baked cod', 16.0),
    ('00000000-0000-0000-0001-000000000303', '00000000-0000-0000-0001-000000000001', '00000000-0000-0000-0001-000000000002', 'Roast potatoes', 5.0);
INSERT INTO recipe_lines (id, tenant_id, menu_item_id, product_id, quantity) VALUES
    ('00000000-0000-0000-0001-000000000601', '00000000-0000-0000-0001-000000000001', '00000000-0000-0000-0001-000000000301', '00000000-0000-0000-0001-000000000101', 0.200),
    ('00000000-0000-0000-0001-000000000602', '00000000-0000-0000-0001-000000000001', '00000000-0000-0000-0001-000000000302', '00000000-0000-0000-0001-000000000102', 0.300),
    ('00000000-0000-0000-0001-000000000603', '00000000-0000-0000-0001-000000000001', '00000000-0000-0000-0001-000000000303', '00000000-0000-0000-0001-000000000103', 0.500);
-- 10 servings of each dish per day for the whole window (2 / 3 / 5 kg per day).
INSERT INTO sales_daily (id, tenant_id, restaurant_id, menu_item_id, sale_date, quantity, revenue)
SELECT gen_random_uuid(), '00000000-0000-0000-0001-000000000001', '00000000-0000-0000-0001-000000000002', '00000000-0000-0000-0001-000000000301', d::date, 10, 10 * 18.0
FROM generate_series(DATE '2026-06-03', DATE '2026-06-30', INTERVAL '1 day') AS d;
INSERT INTO sales_daily (id, tenant_id, restaurant_id, menu_item_id, sale_date, quantity, revenue)
SELECT gen_random_uuid(), '00000000-0000-0000-0001-000000000001', '00000000-0000-0000-0001-000000000002', '00000000-0000-0000-0001-000000000302', d::date, 10, 10 * 16.0
FROM generate_series(DATE '2026-06-03', DATE '2026-06-30', INTERVAL '1 day') AS d;
INSERT INTO sales_daily (id, tenant_id, restaurant_id, menu_item_id, sale_date, quantity, revenue)
SELECT gen_random_uuid(), '00000000-0000-0000-0001-000000000001', '00000000-0000-0000-0001-000000000002', '00000000-0000-0000-0001-000000000303', d::date, 10, 10 * 5.0
FROM generate_series(DATE '2026-06-03', DATE '2026-06-30', INTERVAL '1 day') AS d;

-- ============================================================
-- Scenario 2: stock exactly covers the need (boundary: need = 0)
-- Expected: nothing_to_order; no drafts
-- ============================================================
INSERT INTO tenants (id, name, default_country_code) VALUES ('00000000-0000-0000-0002-000000000001', 'Agent Scenario 2', 'IE');
INSERT INTO restaurants (id, tenant_id, name, country_code) VALUES ('00000000-0000-0000-0002-000000000002', '00000000-0000-0000-0002-000000000001', 'Scenario 2 restaurant', 'IE');
INSERT INTO products (id, tenant_id, name, unit) VALUES
    ('00000000-0000-0000-0002-000000000101', '00000000-0000-0000-0002-000000000001', 'Salmon', 'kg');
INSERT INTO stock (id, tenant_id, restaurant_id, product_id, quantity) VALUES
    ('00000000-0000-0000-0002-000000000401', '00000000-0000-0000-0002-000000000001', '00000000-0000-0000-0002-000000000002', '00000000-0000-0000-0002-000000000101', 14.000);
INSERT INTO suppliers (id, tenant_id, name, country_code, archived_at) VALUES
    ('00000000-0000-0000-0002-000000000201', '00000000-0000-0000-0002-000000000001', 'Supplier A', 'IE', NULL);
INSERT INTO supplier_prices (id, tenant_id, supplier_id, product_id, currency, price, valid_from, valid_to) VALUES
    ('00000000-0000-0000-0002-000000000501', '00000000-0000-0000-0002-000000000001', '00000000-0000-0000-0002-000000000201', '00000000-0000-0000-0002-000000000101', 'EUR', 12.00, DATE '2026-06-01', NULL);
INSERT INTO menu_items (id, tenant_id, restaurant_id, name, price) VALUES
    ('00000000-0000-0000-0002-000000000301', '00000000-0000-0000-0002-000000000001', '00000000-0000-0000-0002-000000000002', 'Grilled salmon', 18.0);
INSERT INTO recipe_lines (id, tenant_id, menu_item_id, product_id, quantity) VALUES
    ('00000000-0000-0000-0002-000000000601', '00000000-0000-0000-0002-000000000001', '00000000-0000-0000-0002-000000000301', '00000000-0000-0000-0002-000000000101', 0.200);
-- 2 kg per day; 2 * 7 - 14 = 0.
INSERT INTO sales_daily (id, tenant_id, restaurant_id, menu_item_id, sale_date, quantity, revenue)
SELECT gen_random_uuid(), '00000000-0000-0000-0002-000000000001', '00000000-0000-0000-0002-000000000002', '00000000-0000-0000-0002-000000000301', d::date, 10, 10 * 18.0
FROM generate_series(DATE '2026-06-03', DATE '2026-06-30', INTERVAL '1 day') AS d;

-- ============================================================
-- Scenario 3: sales in only part of the window
-- Expected: awaiting_approval; Supplier A: salmon 3.500 (14 kg / 28 days * 7)
-- ============================================================
INSERT INTO tenants (id, name, default_country_code) VALUES ('00000000-0000-0000-0003-000000000001', 'Agent Scenario 3', 'IE');
INSERT INTO restaurants (id, tenant_id, name, country_code) VALUES ('00000000-0000-0000-0003-000000000002', '00000000-0000-0000-0003-000000000001', 'Scenario 3 restaurant', 'IE');
INSERT INTO products (id, tenant_id, name, unit) VALUES
    ('00000000-0000-0000-0003-000000000101', '00000000-0000-0000-0003-000000000001', 'Salmon', 'kg');
INSERT INTO stock (id, tenant_id, restaurant_id, product_id, quantity) VALUES
    ('00000000-0000-0000-0003-000000000401', '00000000-0000-0000-0003-000000000001', '00000000-0000-0000-0003-000000000002', '00000000-0000-0000-0003-000000000101', 0);
INSERT INTO suppliers (id, tenant_id, name, country_code, archived_at) VALUES
    ('00000000-0000-0000-0003-000000000201', '00000000-0000-0000-0003-000000000001', 'Supplier A', 'IE', NULL);
INSERT INTO supplier_prices (id, tenant_id, supplier_id, product_id, currency, price, valid_from, valid_to) VALUES
    ('00000000-0000-0000-0003-000000000501', '00000000-0000-0000-0003-000000000001', '00000000-0000-0000-0003-000000000201', '00000000-0000-0000-0003-000000000101', 'EUR', 12.00, DATE '2026-06-01', NULL);
INSERT INTO menu_items (id, tenant_id, restaurant_id, name, price) VALUES
    ('00000000-0000-0000-0003-000000000301', '00000000-0000-0000-0003-000000000001', '00000000-0000-0000-0003-000000000002', 'Grilled salmon', 18.0);
INSERT INTO recipe_lines (id, tenant_id, menu_item_id, product_id, quantity) VALUES
    ('00000000-0000-0000-0003-000000000601', '00000000-0000-0000-0003-000000000001', '00000000-0000-0000-0003-000000000301', '00000000-0000-0000-0003-000000000101', 0.200);
-- Sales on the last 7 days only; days without sales count as zero.
INSERT INTO sales_daily (id, tenant_id, restaurant_id, menu_item_id, sale_date, quantity, revenue)
SELECT gen_random_uuid(), '00000000-0000-0000-0003-000000000001', '00000000-0000-0000-0003-000000000002', '00000000-0000-0000-0003-000000000301', d::date, 10, 10 * 18.0
FROM generate_series(DATE '2026-06-24', DATE '2026-06-30', INTERVAL '1 day') AS d;

-- ============================================================
-- Scenario 4: sales outside the window are ignored
-- Expected: awaiting_approval; Supplier A: salmon 7.000 (only 28 kg from 2026-06-03..30)
-- ============================================================
INSERT INTO tenants (id, name, default_country_code) VALUES ('00000000-0000-0000-0004-000000000001', 'Agent Scenario 4', 'IE');
INSERT INTO restaurants (id, tenant_id, name, country_code) VALUES ('00000000-0000-0000-0004-000000000002', '00000000-0000-0000-0004-000000000001', 'Scenario 4 restaurant', 'IE');
INSERT INTO products (id, tenant_id, name, unit) VALUES
    ('00000000-0000-0000-0004-000000000101', '00000000-0000-0000-0004-000000000001', 'Salmon', 'kg');
INSERT INTO stock (id, tenant_id, restaurant_id, product_id, quantity) VALUES
    ('00000000-0000-0000-0004-000000000401', '00000000-0000-0000-0004-000000000001', '00000000-0000-0000-0004-000000000002', '00000000-0000-0000-0004-000000000101', 0);
INSERT INTO suppliers (id, tenant_id, name, country_code, archived_at) VALUES
    ('00000000-0000-0000-0004-000000000201', '00000000-0000-0000-0004-000000000001', 'Supplier A', 'IE', NULL);
INSERT INTO supplier_prices (id, tenant_id, supplier_id, product_id, currency, price, valid_from, valid_to) VALUES
    ('00000000-0000-0000-0004-000000000501', '00000000-0000-0000-0004-000000000001', '00000000-0000-0000-0004-000000000201', '00000000-0000-0000-0004-000000000101', 'EUR', 12.00, DATE '2026-06-01', NULL);
INSERT INTO menu_items (id, tenant_id, restaurant_id, name, price) VALUES
    ('00000000-0000-0000-0004-000000000301', '00000000-0000-0000-0004-000000000001', '00000000-0000-0000-0004-000000000002', 'Grilled salmon', 18.0);
INSERT INTO recipe_lines (id, tenant_id, menu_item_id, product_id, quantity) VALUES
    ('00000000-0000-0000-0004-000000000601', '00000000-0000-0000-0004-000000000001', '00000000-0000-0000-0004-000000000301', '00000000-0000-0000-0004-000000000101', 0.200);
-- 1 kg per day inside the window.
INSERT INTO sales_daily (id, tenant_id, restaurant_id, menu_item_id, sale_date, quantity, revenue)
SELECT gen_random_uuid(), '00000000-0000-0000-0004-000000000001', '00000000-0000-0000-0004-000000000002', '00000000-0000-0000-0004-000000000301', d::date, 5, 5 * 18.0
FROM generate_series(DATE '2026-06-03', DATE '2026-06-30', INTERVAL '1 day') AS d;
-- 100 kg on the first day before the window (as_of - window_days is excluded).
INSERT INTO sales_daily (id, tenant_id, restaurant_id, menu_item_id, sale_date, quantity, revenue)
SELECT gen_random_uuid(), '00000000-0000-0000-0004-000000000001', '00000000-0000-0000-0004-000000000002', '00000000-0000-0000-0004-000000000301', d::date, 500, 500 * 18.0
FROM generate_series(DATE '2026-06-02', DATE '2026-06-02', INTERVAL '1 day') AS d;
-- 50 kg on the day after as_of.
INSERT INTO sales_daily (id, tenant_id, restaurant_id, menu_item_id, sale_date, quantity, revenue)
SELECT gen_random_uuid(), '00000000-0000-0000-0004-000000000001', '00000000-0000-0000-0004-000000000002', '00000000-0000-0000-0004-000000000301', d::date, 250, 250 * 18.0
FROM generate_series(DATE '2026-07-01', DATE '2026-07-01', INTERVAL '1 day') AS d;

-- ============================================================
-- Scenario 5: stock partly covers the need
-- Expected: awaiting_approval; Supplier A: salmon 9.000 (2 * 7 - 5)
-- ============================================================
INSERT INTO tenants (id, name, default_country_code) VALUES ('00000000-0000-0000-0005-000000000001', 'Agent Scenario 5', 'IE');
INSERT INTO restaurants (id, tenant_id, name, country_code) VALUES ('00000000-0000-0000-0005-000000000002', '00000000-0000-0000-0005-000000000001', 'Scenario 5 restaurant', 'IE');
INSERT INTO products (id, tenant_id, name, unit) VALUES
    ('00000000-0000-0000-0005-000000000101', '00000000-0000-0000-0005-000000000001', 'Salmon', 'kg');
INSERT INTO stock (id, tenant_id, restaurant_id, product_id, quantity) VALUES
    ('00000000-0000-0000-0005-000000000401', '00000000-0000-0000-0005-000000000001', '00000000-0000-0000-0005-000000000002', '00000000-0000-0000-0005-000000000101', 5.000);
INSERT INTO suppliers (id, tenant_id, name, country_code, archived_at) VALUES
    ('00000000-0000-0000-0005-000000000201', '00000000-0000-0000-0005-000000000001', 'Supplier A', 'IE', NULL);
INSERT INTO supplier_prices (id, tenant_id, supplier_id, product_id, currency, price, valid_from, valid_to) VALUES
    ('00000000-0000-0000-0005-000000000501', '00000000-0000-0000-0005-000000000001', '00000000-0000-0000-0005-000000000201', '00000000-0000-0000-0005-000000000101', 'EUR', 12.00, DATE '2026-06-01', NULL);
INSERT INTO menu_items (id, tenant_id, restaurant_id, name, price) VALUES
    ('00000000-0000-0000-0005-000000000301', '00000000-0000-0000-0005-000000000001', '00000000-0000-0000-0005-000000000002', 'Grilled salmon', 18.0);
INSERT INTO recipe_lines (id, tenant_id, menu_item_id, product_id, quantity) VALUES
    ('00000000-0000-0000-0005-000000000601', '00000000-0000-0000-0005-000000000001', '00000000-0000-0000-0005-000000000301', '00000000-0000-0000-0005-000000000101', 0.200);
-- 2 kg per day. Negative stock is impossible here: stock has CHECK (quantity >= 0).
INSERT INTO sales_daily (id, tenant_id, restaurant_id, menu_item_id, sale_date, quantity, revenue)
SELECT gen_random_uuid(), '00000000-0000-0000-0005-000000000001', '00000000-0000-0000-0005-000000000002', '00000000-0000-0000-0005-000000000301', d::date, 10, 10 * 18.0
FROM generate_series(DATE '2026-06-03', DATE '2026-06-30', INTERVAL '1 day') AS d;

-- ============================================================
-- Scenario 6: no offer for the product
-- Expected: needs_attention; no drafts; unorderable: salmon
-- ============================================================
INSERT INTO tenants (id, name, default_country_code) VALUES ('00000000-0000-0000-0006-000000000001', 'Agent Scenario 6', 'IE');
INSERT INTO restaurants (id, tenant_id, name, country_code) VALUES ('00000000-0000-0000-0006-000000000002', '00000000-0000-0000-0006-000000000001', 'Scenario 6 restaurant', 'IE');
INSERT INTO products (id, tenant_id, name, unit) VALUES
    ('00000000-0000-0000-0006-000000000101', '00000000-0000-0000-0006-000000000001', 'Salmon', 'kg');
INSERT INTO stock (id, tenant_id, restaurant_id, product_id, quantity) VALUES
    ('00000000-0000-0000-0006-000000000401', '00000000-0000-0000-0006-000000000001', '00000000-0000-0000-0006-000000000002', '00000000-0000-0000-0006-000000000101', 0);
INSERT INTO suppliers (id, tenant_id, name, country_code, archived_at) VALUES
    ('00000000-0000-0000-0006-000000000201', '00000000-0000-0000-0006-000000000001', 'Supplier A', 'IE', NULL);
INSERT INTO menu_items (id, tenant_id, restaurant_id, name, price) VALUES
    ('00000000-0000-0000-0006-000000000301', '00000000-0000-0000-0006-000000000001', '00000000-0000-0000-0006-000000000002', 'Grilled salmon', 18.0);
INSERT INTO recipe_lines (id, tenant_id, menu_item_id, product_id, quantity) VALUES
    ('00000000-0000-0000-0006-000000000601', '00000000-0000-0000-0006-000000000001', '00000000-0000-0000-0006-000000000301', '00000000-0000-0000-0006-000000000101', 0.200);
-- 2 kg per day; the supplier exists but has no price for salmon.
INSERT INTO sales_daily (id, tenant_id, restaurant_id, menu_item_id, sale_date, quantity, revenue)
SELECT gen_random_uuid(), '00000000-0000-0000-0006-000000000001', '00000000-0000-0000-0006-000000000002', '00000000-0000-0000-0006-000000000301', d::date, 10, 10 * 18.0
FROM generate_series(DATE '2026-06-03', DATE '2026-06-30', INTERVAL '1 day') AS d;

-- ============================================================
-- Scenario 7: cheapest offer wins
-- Expected: awaiting_approval; Supplier B: salmon 14.000
-- ============================================================
INSERT INTO tenants (id, name, default_country_code) VALUES ('00000000-0000-0000-0007-000000000001', 'Agent Scenario 7', 'IE');
INSERT INTO restaurants (id, tenant_id, name, country_code) VALUES ('00000000-0000-0000-0007-000000000002', '00000000-0000-0000-0007-000000000001', 'Scenario 7 restaurant', 'IE');
INSERT INTO products (id, tenant_id, name, unit) VALUES
    ('00000000-0000-0000-0007-000000000101', '00000000-0000-0000-0007-000000000001', 'Salmon', 'kg');
INSERT INTO stock (id, tenant_id, restaurant_id, product_id, quantity) VALUES
    ('00000000-0000-0000-0007-000000000401', '00000000-0000-0000-0007-000000000001', '00000000-0000-0000-0007-000000000002', '00000000-0000-0000-0007-000000000101', 0);
INSERT INTO suppliers (id, tenant_id, name, country_code, archived_at) VALUES
    ('00000000-0000-0000-0007-000000000201', '00000000-0000-0000-0007-000000000001', 'Supplier A', 'IE', NULL),
    ('00000000-0000-0000-0007-000000000202', '00000000-0000-0000-0007-000000000001', 'Supplier B', 'IE', NULL);
INSERT INTO supplier_prices (id, tenant_id, supplier_id, product_id, currency, price, valid_from, valid_to) VALUES
    ('00000000-0000-0000-0007-000000000501', '00000000-0000-0000-0007-000000000001', '00000000-0000-0000-0007-000000000201', '00000000-0000-0000-0007-000000000101', 'EUR', 12.00, DATE '2026-06-01', NULL),
    ('00000000-0000-0000-0007-000000000502', '00000000-0000-0000-0007-000000000001', '00000000-0000-0000-0007-000000000202', '00000000-0000-0000-0007-000000000101', 'EUR', 10.00, DATE '2026-06-01', NULL);
INSERT INTO menu_items (id, tenant_id, restaurant_id, name, price) VALUES
    ('00000000-0000-0000-0007-000000000301', '00000000-0000-0000-0007-000000000001', '00000000-0000-0000-0007-000000000002', 'Grilled salmon', 18.0);
INSERT INTO recipe_lines (id, tenant_id, menu_item_id, product_id, quantity) VALUES
    ('00000000-0000-0000-0007-000000000601', '00000000-0000-0000-0007-000000000001', '00000000-0000-0000-0007-000000000301', '00000000-0000-0000-0007-000000000101', 0.200);
-- 2 kg per day.
INSERT INTO sales_daily (id, tenant_id, restaurant_id, menu_item_id, sale_date, quantity, revenue)
SELECT gen_random_uuid(), '00000000-0000-0000-0007-000000000001', '00000000-0000-0000-0007-000000000002', '00000000-0000-0000-0007-000000000301', d::date, 10, 10 * 18.0
FROM generate_series(DATE '2026-06-03', DATE '2026-06-30', INTERVAL '1 day') AS d;

-- ============================================================
-- Scenario 8: expired offer and archived supplier are skipped
-- Expected: awaiting_approval; Supplier C: salmon 14.000
-- ============================================================
INSERT INTO tenants (id, name, default_country_code) VALUES ('00000000-0000-0000-0008-000000000001', 'Agent Scenario 8', 'IE');
INSERT INTO restaurants (id, tenant_id, name, country_code) VALUES ('00000000-0000-0000-0008-000000000002', '00000000-0000-0000-0008-000000000001', 'Scenario 8 restaurant', 'IE');
INSERT INTO products (id, tenant_id, name, unit) VALUES
    ('00000000-0000-0000-0008-000000000101', '00000000-0000-0000-0008-000000000001', 'Salmon', 'kg');
INSERT INTO stock (id, tenant_id, restaurant_id, product_id, quantity) VALUES
    ('00000000-0000-0000-0008-000000000401', '00000000-0000-0000-0008-000000000001', '00000000-0000-0000-0008-000000000002', '00000000-0000-0000-0008-000000000101', 0);
INSERT INTO suppliers (id, tenant_id, name, country_code, archived_at) VALUES
    ('00000000-0000-0000-0008-000000000201', '00000000-0000-0000-0008-000000000001', 'Supplier A', 'IE', NULL),
    ('00000000-0000-0000-0008-000000000202', '00000000-0000-0000-0008-000000000001', 'Supplier B', 'IE', '2026-06-01 00:00:00+00'),
    ('00000000-0000-0000-0008-000000000203', '00000000-0000-0000-0008-000000000001', 'Supplier C', 'IE', NULL);
INSERT INTO supplier_prices (id, tenant_id, supplier_id, product_id, currency, price, valid_from, valid_to) VALUES
    ('00000000-0000-0000-0008-000000000501', '00000000-0000-0000-0008-000000000001', '00000000-0000-0000-0008-000000000201', '00000000-0000-0000-0008-000000000101', 'EUR', 8.00, DATE '2026-06-01', DATE '2026-06-25'),
    ('00000000-0000-0000-0008-000000000502', '00000000-0000-0000-0008-000000000001', '00000000-0000-0000-0008-000000000202', '00000000-0000-0000-0008-000000000101', 'EUR', 9.00, DATE '2026-06-01', NULL),
    ('00000000-0000-0000-0008-000000000503', '00000000-0000-0000-0008-000000000001', '00000000-0000-0000-0008-000000000203', '00000000-0000-0000-0008-000000000101', 'EUR', 12.00, DATE '2026-06-01', NULL);
INSERT INTO menu_items (id, tenant_id, restaurant_id, name, price) VALUES
    ('00000000-0000-0000-0008-000000000301', '00000000-0000-0000-0008-000000000001', '00000000-0000-0000-0008-000000000002', 'Grilled salmon', 18.0);
INSERT INTO recipe_lines (id, tenant_id, menu_item_id, product_id, quantity) VALUES
    ('00000000-0000-0000-0008-000000000601', '00000000-0000-0000-0008-000000000001', '00000000-0000-0000-0008-000000000301', '00000000-0000-0000-0008-000000000101', 0.200);
-- 2 kg per day. A expired on 2026-06-25, B is archived.
INSERT INTO sales_daily (id, tenant_id, restaurant_id, menu_item_id, sale_date, quantity, revenue)
SELECT gen_random_uuid(), '00000000-0000-0000-0008-000000000001', '00000000-0000-0000-0008-000000000002', '00000000-0000-0000-0008-000000000301', d::date, 10, 10 * 18.0
FROM generate_series(DATE '2026-06-03', DATE '2026-06-30', INTERVAL '1 day') AS d;

-- ============================================================
-- Scenario 9: one product in several recipes
-- Expected: awaiting_approval; Supplier A: one line, salmon 17.500 (2.5 kg per day)
-- ============================================================
INSERT INTO tenants (id, name, default_country_code) VALUES ('00000000-0000-0000-0009-000000000001', 'Agent Scenario 9', 'IE');
INSERT INTO restaurants (id, tenant_id, name, country_code) VALUES ('00000000-0000-0000-0009-000000000002', '00000000-0000-0000-0009-000000000001', 'Scenario 9 restaurant', 'IE');
INSERT INTO products (id, tenant_id, name, unit) VALUES
    ('00000000-0000-0000-0009-000000000101', '00000000-0000-0000-0009-000000000001', 'Salmon', 'kg');
INSERT INTO stock (id, tenant_id, restaurant_id, product_id, quantity) VALUES
    ('00000000-0000-0000-0009-000000000401', '00000000-0000-0000-0009-000000000001', '00000000-0000-0000-0009-000000000002', '00000000-0000-0000-0009-000000000101', 0);
INSERT INTO suppliers (id, tenant_id, name, country_code, archived_at) VALUES
    ('00000000-0000-0000-0009-000000000201', '00000000-0000-0000-0009-000000000001', 'Supplier A', 'IE', NULL);
INSERT INTO supplier_prices (id, tenant_id, supplier_id, product_id, currency, price, valid_from, valid_to) VALUES
    ('00000000-0000-0000-0009-000000000501', '00000000-0000-0000-0009-000000000001', '00000000-0000-0000-0009-000000000201', '00000000-0000-0000-0009-000000000101', 'EUR', 12.00, DATE '2026-06-01', NULL);
INSERT INTO menu_items (id, tenant_id, restaurant_id, name, price) VALUES
    ('00000000-0000-0000-0009-000000000301', '00000000-0000-0000-0009-000000000001', '00000000-0000-0000-0009-000000000002', 'Grilled salmon', 18.0),
    ('00000000-0000-0000-0009-000000000302', '00000000-0000-0000-0009-000000000001', '00000000-0000-0000-0009-000000000002', 'Salmon salad', 12.0);
INSERT INTO recipe_lines (id, tenant_id, menu_item_id, product_id, quantity) VALUES
    ('00000000-0000-0000-0009-000000000601', '00000000-0000-0000-0009-000000000001', '00000000-0000-0000-0009-000000000301', '00000000-0000-0000-0009-000000000101', 0.200),
    ('00000000-0000-0000-0009-000000000602', '00000000-0000-0000-0009-000000000001', '00000000-0000-0000-0009-000000000302', '00000000-0000-0000-0009-000000000101', 0.100);
-- 10 * 0.2 + 5 * 0.1 = 2.5 kg per day.
INSERT INTO sales_daily (id, tenant_id, restaurant_id, menu_item_id, sale_date, quantity, revenue)
SELECT gen_random_uuid(), '00000000-0000-0000-0009-000000000001', '00000000-0000-0000-0009-000000000002', '00000000-0000-0000-0009-000000000301', d::date, 10, 10 * 18.0
FROM generate_series(DATE '2026-06-03', DATE '2026-06-30', INTERVAL '1 day') AS d;
INSERT INTO sales_daily (id, tenant_id, restaurant_id, menu_item_id, sale_date, quantity, revenue)
SELECT gen_random_uuid(), '00000000-0000-0000-0009-000000000001', '00000000-0000-0000-0009-000000000002', '00000000-0000-0000-0009-000000000302', d::date, 5, 5 * 12.0
FROM generate_series(DATE '2026-06-03', DATE '2026-06-30', INTERVAL '1 day') AS d;

-- ============================================================
-- Scenario 10: tenant isolation (run for this tenant)
-- Expected: awaiting_approval; Supplier A of tenant 10: salmon 14.000 at its own offer
-- ============================================================
INSERT INTO tenants (id, name, default_country_code) VALUES ('00000000-0000-0000-0010-000000000001', 'Agent Scenario 10', 'IE');
INSERT INTO restaurants (id, tenant_id, name, country_code) VALUES ('00000000-0000-0000-0010-000000000002', '00000000-0000-0000-0010-000000000001', 'Scenario 10 restaurant', 'IE');
INSERT INTO products (id, tenant_id, name, unit) VALUES
    ('00000000-0000-0000-0010-000000000101', '00000000-0000-0000-0010-000000000001', 'Salmon', 'kg');
INSERT INTO stock (id, tenant_id, restaurant_id, product_id, quantity) VALUES
    ('00000000-0000-0000-0010-000000000401', '00000000-0000-0000-0010-000000000001', '00000000-0000-0000-0010-000000000002', '00000000-0000-0000-0010-000000000101', 0);
INSERT INTO suppliers (id, tenant_id, name, country_code, archived_at) VALUES
    ('00000000-0000-0000-0010-000000000201', '00000000-0000-0000-0010-000000000001', 'Supplier A', 'IE', NULL);
INSERT INTO supplier_prices (id, tenant_id, supplier_id, product_id, currency, price, valid_from, valid_to) VALUES
    ('00000000-0000-0000-0010-000000000501', '00000000-0000-0000-0010-000000000001', '00000000-0000-0000-0010-000000000201', '00000000-0000-0000-0010-000000000101', 'EUR', 12.00, DATE '2026-06-01', NULL);
INSERT INTO menu_items (id, tenant_id, restaurant_id, name, price) VALUES
    ('00000000-0000-0000-0010-000000000301', '00000000-0000-0000-0010-000000000001', '00000000-0000-0000-0010-000000000002', 'Grilled salmon', 18.0);
INSERT INTO recipe_lines (id, tenant_id, menu_item_id, product_id, quantity) VALUES
    ('00000000-0000-0000-0010-000000000601', '00000000-0000-0000-0010-000000000001', '00000000-0000-0000-0010-000000000301', '00000000-0000-0000-0010-000000000101', 0.200);
-- 2 kg per day.
INSERT INTO sales_daily (id, tenant_id, restaurant_id, menu_item_id, sale_date, quantity, revenue)
SELECT gen_random_uuid(), '00000000-0000-0000-0010-000000000001', '00000000-0000-0000-0010-000000000002', '00000000-0000-0000-0010-000000000301', d::date, 10, 10 * 18.0
FROM generate_series(DATE '2026-06-03', DATE '2026-06-30', INTERVAL '1 day') AS d;

-- ============================================================
-- Scenario 10b: other tenant for scenario 10 (never run directly)
-- Expected: must not affect scenario 10
-- ============================================================
INSERT INTO tenants (id, name, default_country_code) VALUES ('00000000-0000-0000-0110-000000000001', 'Agent Scenario 10b', 'IE');
INSERT INTO restaurants (id, tenant_id, name, country_code) VALUES ('00000000-0000-0000-0110-000000000002', '00000000-0000-0000-0110-000000000001', 'Scenario 10b restaurant', 'IE');
INSERT INTO products (id, tenant_id, name, unit) VALUES
    ('00000000-0000-0000-0110-000000000101', '00000000-0000-0000-0110-000000000001', 'Salmon', 'kg');
INSERT INTO stock (id, tenant_id, restaurant_id, product_id, quantity) VALUES
    ('00000000-0000-0000-0110-000000000401', '00000000-0000-0000-0110-000000000001', '00000000-0000-0000-0110-000000000002', '00000000-0000-0000-0110-000000000101', 500.000);
INSERT INTO suppliers (id, tenant_id, name, country_code, archived_at) VALUES
    ('00000000-0000-0000-0110-000000000201', '00000000-0000-0000-0110-000000000001', 'Cheap supplier', 'IE', NULL);
INSERT INTO supplier_prices (id, tenant_id, supplier_id, product_id, currency, price, valid_from, valid_to) VALUES
    ('00000000-0000-0000-0110-000000000501', '00000000-0000-0000-0110-000000000001', '00000000-0000-0000-0110-000000000201', '00000000-0000-0000-0110-000000000101', 'EUR', 5.00, DATE '2026-06-01', NULL);
INSERT INTO menu_items (id, tenant_id, restaurant_id, name, price) VALUES
    ('00000000-0000-0000-0110-000000000301', '00000000-0000-0000-0110-000000000001', '00000000-0000-0000-0110-000000000002', 'Grilled salmon', 18.0);
INSERT INTO recipe_lines (id, tenant_id, menu_item_id, product_id, quantity) VALUES
    ('00000000-0000-0000-0110-000000000601', '00000000-0000-0000-0110-000000000001', '00000000-0000-0000-0110-000000000301', '00000000-0000-0000-0110-000000000101', 0.200);
-- 100 kg per day.
INSERT INTO sales_daily (id, tenant_id, restaurant_id, menu_item_id, sale_date, quantity, revenue)
SELECT gen_random_uuid(), '00000000-0000-0000-0110-000000000001', '00000000-0000-0000-0110-000000000002', '00000000-0000-0000-0110-000000000301', d::date, 500, 500 * 18.0
FROM generate_series(DATE '2026-06-03', DATE '2026-06-30', INTERVAL '1 day') AS d;

-- ============================================================
-- Scenario 11: exact need of 8 kg of rice
-- Expected: awaiting_approval; Supplier A: rice 8.000 (32 kg / 28 * 7 = 8 exactly)
-- ============================================================
INSERT INTO tenants (id, name, default_country_code) VALUES ('00000000-0000-0000-0011-000000000001', 'Agent Scenario 11', 'IE');
INSERT INTO restaurants (id, tenant_id, name, country_code) VALUES ('00000000-0000-0000-0011-000000000002', '00000000-0000-0000-0011-000000000001', 'Scenario 11 restaurant', 'IE');
INSERT INTO products (id, tenant_id, name, unit) VALUES
    ('00000000-0000-0000-0011-000000000101', '00000000-0000-0000-0011-000000000001', 'Rice', 'kg');
INSERT INTO stock (id, tenant_id, restaurant_id, product_id, quantity) VALUES
    ('00000000-0000-0000-0011-000000000401', '00000000-0000-0000-0011-000000000001', '00000000-0000-0000-0011-000000000002', '00000000-0000-0000-0011-000000000101', 0);
INSERT INTO suppliers (id, tenant_id, name, country_code, archived_at) VALUES
    ('00000000-0000-0000-0011-000000000201', '00000000-0000-0000-0011-000000000001', 'Supplier A', 'IE', NULL);
INSERT INTO supplier_prices (id, tenant_id, supplier_id, product_id, currency, price, valid_from, valid_to) VALUES
    ('00000000-0000-0000-0011-000000000501', '00000000-0000-0000-0011-000000000001', '00000000-0000-0000-0011-000000000201', '00000000-0000-0000-0011-000000000101', 'EUR', 2.00, DATE '2026-06-01', NULL);
INSERT INTO menu_items (id, tenant_id, restaurant_id, name, price) VALUES
    ('00000000-0000-0000-0011-000000000301', '00000000-0000-0000-0011-000000000001', '00000000-0000-0000-0011-000000000002', 'Rice bowl', 9.0);
INSERT INTO recipe_lines (id, tenant_id, menu_item_id, product_id, quantity) VALUES
    ('00000000-0000-0000-0011-000000000601', '00000000-0000-0000-0011-000000000001', '00000000-0000-0000-0011-000000000301', '00000000-0000-0000-0011-000000000101', 0.500);
-- 4 * 0.5 kg on 16 days = 32 kg in the window.
INSERT INTO sales_daily (id, tenant_id, restaurant_id, menu_item_id, sale_date, quantity, revenue)
SELECT gen_random_uuid(), '00000000-0000-0000-0011-000000000001', '00000000-0000-0000-0011-000000000002', '00000000-0000-0000-0011-000000000301', d::date, 4, 4 * 9.0
FROM generate_series(DATE '2026-06-15', DATE '2026-06-30', INTERVAL '1 day') AS d;

-- ============================================================
-- Scenario 12: equal prices are broken by the lower supplier_id
-- Expected: awaiting_approval; Supplier A (lower id): salmon 14.000
-- ============================================================
INSERT INTO tenants (id, name, default_country_code) VALUES ('00000000-0000-0000-0012-000000000001', 'Agent Scenario 12', 'IE');
INSERT INTO restaurants (id, tenant_id, name, country_code) VALUES ('00000000-0000-0000-0012-000000000002', '00000000-0000-0000-0012-000000000001', 'Scenario 12 restaurant', 'IE');
INSERT INTO products (id, tenant_id, name, unit) VALUES
    ('00000000-0000-0000-0012-000000000101', '00000000-0000-0000-0012-000000000001', 'Salmon', 'kg');
INSERT INTO stock (id, tenant_id, restaurant_id, product_id, quantity) VALUES
    ('00000000-0000-0000-0012-000000000401', '00000000-0000-0000-0012-000000000001', '00000000-0000-0000-0012-000000000002', '00000000-0000-0000-0012-000000000101', 0);
INSERT INTO suppliers (id, tenant_id, name, country_code, archived_at) VALUES
    ('00000000-0000-0000-0012-000000000201', '00000000-0000-0000-0012-000000000001', 'Supplier A', 'IE', NULL),
    ('00000000-0000-0000-0012-000000000202', '00000000-0000-0000-0012-000000000001', 'Supplier B', 'IE', NULL);
INSERT INTO supplier_prices (id, tenant_id, supplier_id, product_id, currency, price, valid_from, valid_to) VALUES
    ('00000000-0000-0000-0012-000000000501', '00000000-0000-0000-0012-000000000001', '00000000-0000-0000-0012-000000000202', '00000000-0000-0000-0012-000000000101', 'EUR', 10.00, DATE '2026-06-01', NULL),
    ('00000000-0000-0000-0012-000000000502', '00000000-0000-0000-0012-000000000001', '00000000-0000-0000-0012-000000000201', '00000000-0000-0000-0012-000000000101', 'EUR', 10.00, DATE '2026-06-01', NULL);
INSERT INTO menu_items (id, tenant_id, restaurant_id, name, price) VALUES
    ('00000000-0000-0000-0012-000000000301', '00000000-0000-0000-0012-000000000001', '00000000-0000-0000-0012-000000000002', 'Grilled salmon', 18.0);
INSERT INTO recipe_lines (id, tenant_id, menu_item_id, product_id, quantity) VALUES
    ('00000000-0000-0000-0012-000000000601', '00000000-0000-0000-0012-000000000001', '00000000-0000-0000-0012-000000000301', '00000000-0000-0000-0012-000000000101', 0.200);
-- 2 kg per day.
INSERT INTO sales_daily (id, tenant_id, restaurant_id, menu_item_id, sale_date, quantity, revenue)
SELECT gen_random_uuid(), '00000000-0000-0000-0012-000000000001', '00000000-0000-0000-0012-000000000002', '00000000-0000-0000-0012-000000000301', d::date, 10, 10 * 18.0
FROM generate_series(DATE '2026-06-03', DATE '2026-06-30', INTERVAL '1 day') AS d;

-- ============================================================
-- Scenario 13: offer ending exactly on as_of is not valid (as_of < valid_to)
-- Expected: awaiting_approval; Supplier C: salmon 14.000
-- ============================================================
INSERT INTO tenants (id, name, default_country_code) VALUES ('00000000-0000-0000-0013-000000000001', 'Agent Scenario 13', 'IE');
INSERT INTO restaurants (id, tenant_id, name, country_code) VALUES ('00000000-0000-0000-0013-000000000002', '00000000-0000-0000-0013-000000000001', 'Scenario 13 restaurant', 'IE');
INSERT INTO products (id, tenant_id, name, unit) VALUES
    ('00000000-0000-0000-0013-000000000101', '00000000-0000-0000-0013-000000000001', 'Salmon', 'kg');
INSERT INTO stock (id, tenant_id, restaurant_id, product_id, quantity) VALUES
    ('00000000-0000-0000-0013-000000000401', '00000000-0000-0000-0013-000000000001', '00000000-0000-0000-0013-000000000002', '00000000-0000-0000-0013-000000000101', 0);
INSERT INTO suppliers (id, tenant_id, name, country_code, archived_at) VALUES
    ('00000000-0000-0000-0013-000000000201', '00000000-0000-0000-0013-000000000001', 'Supplier A', 'IE', NULL),
    ('00000000-0000-0000-0013-000000000203', '00000000-0000-0000-0013-000000000001', 'Supplier C', 'IE', NULL);
INSERT INTO supplier_prices (id, tenant_id, supplier_id, product_id, currency, price, valid_from, valid_to) VALUES
    ('00000000-0000-0000-0013-000000000501', '00000000-0000-0000-0013-000000000001', '00000000-0000-0000-0013-000000000201', '00000000-0000-0000-0013-000000000101', 'EUR', 8.00, DATE '2026-06-01', DATE '2026-06-30'),
    ('00000000-0000-0000-0013-000000000502', '00000000-0000-0000-0013-000000000001', '00000000-0000-0000-0013-000000000203', '00000000-0000-0000-0013-000000000101', 'EUR', 12.00, DATE '2026-06-01', NULL);
INSERT INTO menu_items (id, tenant_id, restaurant_id, name, price) VALUES
    ('00000000-0000-0000-0013-000000000301', '00000000-0000-0000-0013-000000000001', '00000000-0000-0000-0013-000000000002', 'Grilled salmon', 18.0);
INSERT INTO recipe_lines (id, tenant_id, menu_item_id, product_id, quantity) VALUES
    ('00000000-0000-0000-0013-000000000601', '00000000-0000-0000-0013-000000000001', '00000000-0000-0000-0013-000000000301', '00000000-0000-0000-0013-000000000101', 0.200);
-- 2 kg per day.
INSERT INTO sales_daily (id, tenant_id, restaurant_id, menu_item_id, sale_date, quantity, revenue)
SELECT gen_random_uuid(), '00000000-0000-0000-0013-000000000001', '00000000-0000-0000-0013-000000000002', '00000000-0000-0000-0013-000000000301', d::date, 10, 10 * 18.0
FROM generate_series(DATE '2026-06-03', DATE '2026-06-30', INTERVAL '1 day') AS d;

-- ============================================================
-- Scenario 14: offer only in another currency
-- Expected: needs_attention; no drafts; unorderable: salmon
-- ============================================================
INSERT INTO tenants (id, name, default_country_code) VALUES ('00000000-0000-0000-0014-000000000001', 'Agent Scenario 14', 'IE');
INSERT INTO restaurants (id, tenant_id, name, country_code) VALUES ('00000000-0000-0000-0014-000000000002', '00000000-0000-0000-0014-000000000001', 'Scenario 14 restaurant', 'IE');
INSERT INTO products (id, tenant_id, name, unit) VALUES
    ('00000000-0000-0000-0014-000000000101', '00000000-0000-0000-0014-000000000001', 'Salmon', 'kg');
INSERT INTO stock (id, tenant_id, restaurant_id, product_id, quantity) VALUES
    ('00000000-0000-0000-0014-000000000401', '00000000-0000-0000-0014-000000000001', '00000000-0000-0000-0014-000000000002', '00000000-0000-0000-0014-000000000101', 0);
INSERT INTO suppliers (id, tenant_id, name, country_code, archived_at) VALUES
    ('00000000-0000-0000-0014-000000000201', '00000000-0000-0000-0014-000000000001', 'Supplier A', 'IE', NULL);
INSERT INTO supplier_prices (id, tenant_id, supplier_id, product_id, currency, price, valid_from, valid_to) VALUES
    ('00000000-0000-0000-0014-000000000501', '00000000-0000-0000-0014-000000000001', '00000000-0000-0000-0014-000000000201', '00000000-0000-0000-0014-000000000101', 'GBP', 10.00, DATE '2026-06-01', NULL);
INSERT INTO menu_items (id, tenant_id, restaurant_id, name, price) VALUES
    ('00000000-0000-0000-0014-000000000301', '00000000-0000-0000-0014-000000000001', '00000000-0000-0000-0014-000000000002', 'Grilled salmon', 18.0);
INSERT INTO recipe_lines (id, tenant_id, menu_item_id, product_id, quantity) VALUES
    ('00000000-0000-0000-0014-000000000601', '00000000-0000-0000-0014-000000000001', '00000000-0000-0000-0014-000000000301', '00000000-0000-0000-0014-000000000101', 0.200);
-- 2 kg per day; the order currency is EUR.
INSERT INTO sales_daily (id, tenant_id, restaurant_id, menu_item_id, sale_date, quantity, revenue)
SELECT gen_random_uuid(), '00000000-0000-0000-0014-000000000001', '00000000-0000-0000-0014-000000000002', '00000000-0000-0000-0014-000000000301', d::date, 10, 10 * 18.0
FROM generate_series(DATE '2026-06-03', DATE '2026-06-30', INTERVAL '1 day') AS d;

COMMIT;
