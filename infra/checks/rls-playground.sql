\echo '=== SETUP ==='

SET ROLE kitchenops_migrator;
DROP TABLE IF EXISTS play_stock;

CREATE TABLE play_stock (
    id serial primary key,
    tenant_id uuid default nullif(current_setting('app.tenant_id', true), '')::uuid,
    item text not null
);

ALTER TABLE play_stock ENABLE ROW LEVEL SECURITY;
ALTER TABLE play_stock FORCE ROW LEVEL SECURITY;

CREATE POLICY tenant_isolation ON play_stock FOR ALL 
USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);

RESET ROLE;

SET ROLE kitchenops_seeder;

INSERT INTO play_stock ( tenant_id, item) VALUES ( '00000000-0000-0000-0000-00000000000a', 'A');
INSERT INTO play_stock ( tenant_id, item) VALUES ( '00000000-0000-0000-0000-00000000000b', 'B');  

RESET ROLE;

\echo '=== E1: SELECT bez tenanta ==='
--PRZEWIDUJĘ zwrot zero wierszy, ponieważ w zapytaniu nie ustawiam
-- parametru app.tenant_id, a polisa wymaga jego poprawnego ustawienia
--WYNIK 0 rows - zwrot zero wierszy
SET ROLE kitchenops_app;

SELECT * FROM play_stock;
RESET ROLE;

\echo '=== E2a: UPDATE zmieniający tenant_id ==='
--PRZEWIDUJĘ UPDATE 1 ponieważ tenant_id jest taki sam w update jak w sesji
-- WYNIK psql:/checks/rls-playground.sql:42: ERROR:  new row violates row-level security policy for table "play_stock"
-- Dzieje się tak ponieważ WITH CHECK sprawdza również nowy wiersz "po update"
SET ROLE kitchenops_app;
BEGIN;

SET LOCAL app.tenant_id TO '00000000-0000-0000-0000-00000000000a';
UPDATE play_stock SET tenant_id = '00000000-0000-0000-0000-00000000000b' WHERE tenant_id = '00000000-0000-0000-0000-00000000000a';

ROLLBACK;
RESET ROLE;

\echo '=== E2b: UPDATE cudzego wiersza'
--PRZEWIDUJĘ UPDATE 0 ponieważ tenant_id jest inny niż w sesji 
--WYNIK UPDATE 0
SET ROLE kitchenops_app;
BEGIN;
SET LOCAL app.tenant_id TO '00000000-0000-0000-0000-00000000000a';
UPDATE play_stock SET item = 'X' WHERE tenant_id = '00000000-0000-0000-0000-00000000000b';
ROLLBACK;
RESET ROLE;