SET ROLE kitchenops_seeder;

INSERT INTO countries (code, name, currency, timezone) VALUES
('IE', 'Ireland', 'EUR', 'Europe/Dublin')
ON CONFLICT DO NOTHING;

INSERT INTO countries (code, name, currency, timezone) VALUES
('MT', 'Malta', 'EUR', 'Europe/Malta')
ON CONFLICT DO NOTHING;

INSERT INTO vat_rates (country_code, category, rate, valid_from, valid_to) VALUES
('IE', 'standard', 23, '2026-01-01', NULL)
ON CONFLICT DO NOTHING;

INSERT INTO vat_rates (country_code, category, rate, valid_from, valid_to) VALUES
('MT', 'standard', 18, '2026-01-01', NULL)
ON CONFLICT DO NOTHING;

INSERT INTO tenants (id, name, default_country_code) VALUES
('00000000-0000-0000-0000-00000000000a', 'Test Tenant', 'IE'),
('00000000-0000-0000-0000-00000000000b', 'Another tenant', 'MT')
ON CONFLICT DO NOTHING;

INSERT INTO restaurants (id, tenant_id, name, country_code) VALUES
('00000000-0000-0000-0000-00000000000c', '00000000-0000-0000-0000-00000000000a', 'First restaurant', 'IE'),
('00000000-0000-0000-0000-00000000000d', '00000000-0000-0000-0000-00000000000a', 'Second restaurant', 'MT'),
('00000000-0000-0000-0000-00000000000e', '00000000-0000-0000-0000-00000000000b', 'Third restaurant', 'MT'),
('00000000-0000-0000-0000-00000000000f', '00000000-0000-0000-0000-00000000000b', 'Fourth restaurant', 'IE')
ON CONFLICT DO NOTHING;

INSERT INTO products (id, tenant_id, name, unit) VALUES
('00000000-0000-0000-0000-0000000000a1', '00000000-0000-0000-0000-00000000000a', 'Salmon', 'kg'),
('00000000-0000-0000-0000-0000000000b1', '00000000-0000-0000-0000-00000000000b', 'Salmon', 'kg')
ON CONFLICT DO NOTHING;

INSERT INTO stock (id, tenant_id, restaurant_id, product_id, quantity) VALUES
('00000000-0000-0000-0000-0000000000c1', '00000000-0000-0000-0000-00000000000a', '00000000-0000-0000-0000-00000000000c', '00000000-0000-0000-0000-0000000000a1', 10)
ON CONFLICT DO NOTHING;

RESET ROLE;