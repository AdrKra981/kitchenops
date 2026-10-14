\echo '=== SETUP ==='

SET ROLE kitchenops_migrator;
DROP VIEW IF EXISTS play_v_stock;
DROP VIEW IF EXISTS play_v_stock_admin;
DROP TABLE IF EXISTS play_stock;
DROP TABLE IF EXISTS play_documents;

CREATE TABLE play_stock (
    id serial primary key,
    tenant_id uuid not null default nullif(current_setting('app.tenant_id', true), '')::uuid,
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

\echo '=== E2b: UPDATE cudzego wiersza ==='
--PRZEWIDUJĘ UPDATE 0 ponieważ tenant_id jest inny niż w sesji 
--WYNIK UPDATE 0
SET ROLE kitchenops_app;
BEGIN;
SET LOCAL app.tenant_id TO '00000000-0000-0000-0000-00000000000a';
UPDATE play_stock SET item = 'X' WHERE tenant_id = '00000000-0000-0000-0000-00000000000b';
ROLLBACK;
RESET ROLE;

\echo '=== E3a: set_config(..., false) — "request 1" ustawia tenanta A na SESJĘ ==='
SET ROLE kitchenops_app;
BEGIN;
SELECT set_config('app.tenant_id', '00000000-0000-0000-0000-00000000000a', false);
COMMIT;

\echo '=== E3a: "request 2" — NIE ustawia tenanta ==='
-- PRZEWIDUJĘ: Że ustawienie wyjdzie poza transakcje (brak ROLLBACK) i dojdzie do wycieku danych
-- WYNIK: Otrzymałem current tenanta oraz jego dane z play_stock. 
-- Przy kitchen ops jedna sieć restauracji mogła by wejść w posiadanie innej sieci restauracji, ponieważ kolejny request nie resetuje nam ustawienia tenant_id i zostaję ono z poprzedniej transakcji, można temu zapobiec poprzez dodanie true w set_config, co spowoduje że ustawienie będzie działało do końca transakcji lub reset tenant_id po wykonaniu działań w transakcji
SELECT current_setting('app.tenant_id', true);
SELECT * FROM play_stock;

\echo '=== E3b: sprzątanie ==='
RESET app.tenant_id;

\echo '=== E3c: set_config(..., true) — "request 1" ustawia tenanta A na TRANSAKCJĘ ==='
BEGIN;
SELECT set_config('app.tenant_id', '00000000-0000-0000-0000-00000000000a', true);
COMMIT;

\echo '=== E3c: "request 2" — NIE ustawia tenanta ==='
-- PRZEWIDUJĘ: Że tym razem zwrócone zostanie z pierwszego selectu pusty string, a z drugiego zero wierszy
-- WYNIK: Zwrócono current setting (1 row)? oraz zero wierszy
SELECT current_setting('app.tenant_id', true);
SELECT * FROM play_stock;

RESET ROLE;

\echo '=== E4: widok tworzony przez admina vs migratora ==='
CREATE VIEW play_v_stock_admin AS SELECT tenant_id, item FROM play_stock;
SET ROLE kitchenops_migrator;
CREATE VIEW play_v_stock AS SELECT tenant_id, item FROM play_stock;
RESET ROLE;
GRANT SELECT ON play_v_stock_admin TO ai_readonly;
GRANT SELECT ON play_v_stock TO ai_readonly;

-- PRZEWIDUJĘ (widok admina): zwróci 2 rows
-- WYNIK 2 rows
-- PRZEWIDUJĘ (widok migratora): zwróci 1 rows należący do A
-- WYNIK 1 rows
-- PRZEWIDUJĘ (tabela wprost): również zwróci 1 rows należący do A
-- WYNIK Permission denied, dzieje się tak przez brak GRANT dla ai_readonly na tabele play_stock, a grant dzieje się przed rls.
SET ROLE ai_readonly;
BEGIN;
SET LOCAL app.tenant_id TO '00000000-0000-0000-0000-00000000000a';
SELECT * FROM play_v_stock_admin;
SELECT * FROM play_v_stock;
SELECT * FROM play_stock;
ROLLBACK;
RESET ROLE;

\echo '=== E5: play_documents ==='
SET ROLE kitchenops_migrator;
CREATE TABLE play_documents(
    id serial primary key,
    tenant_id uuid default nullif(current_setting('app.tenant_id', true), '')::uuid,
    name text not null
);

ALTER TABLE play_documents ENABLE ROW LEVEL SECURITY;
ALTER TABLE play_documents FORCE ROW LEVEL SECURITY;

CREATE POLICY select_policy ON play_documents FOR SELECT 
USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid OR tenant_id IS NULL);

CREATE POLICY insert_policy ON play_documents FOR INSERT
WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);

CREATE POLICY update_policy ON play_documents FOR UPDATE
USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);

CREATE POLICY delete_policy ON play_documents FOR DELETE
USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
RESET ROLE;
SET ROLE kitchenops_seeder;
INSERT INTO play_documents (tenant_id, name) VALUES ( NULL, 'document UE');
INSERT INTO play_documents (tenant_id, name) VALUES ( '00000000-0000-0000-0000-00000000000a', 'document A');
INSERT INTO play_documents (tenant_id, name) VALUES ( '00000000-0000-0000-0000-00000000000b', 'document B');
RESET ROLE;
SET ROLE kitchenops_app;

-- SELECT wszystkiego przewiduje że zobaczy wiersz należący do siebie oraz ten z NULL w tenant_id
-- WYNIK zwrócił dwa wiersze ten dla siebie i z tenant_id null
BEGIN;
SET LOCAL app.tenant_id TO '00000000-0000-0000-0000-00000000000a';
SELECT * FROM play_documents;
ROLLBACK;
-- UPDATE dokumentu UE, nie zostanie zedytowany ponieważ tenant_id się nie zgodzą
-- WYNIK UPDATE 0
BEGIN;
SET LOCAL app.tenant_id TO '00000000-0000-0000-0000-00000000000a';
UPDATE play_documents SET name = 'document EU updated' WHERE name = 'document UE';
ROLLBACK;
-- DELETE dokumentu B się nie uda, ponieważ tenant_id jest niepoprawny
-- WYNIK DELETE 0
BEGIN;
SET LOCAL app.tenant_id TO '00000000-0000-0000-0000-00000000000a';
DELETE FROM play_documents WHERE name = 'document B';
ROLLBACK;
-- INSERT documentu z tenant_id B nie uda się zwróci błąd związany z row level security
-- WYNIK psql:/checks/rls-playground.sql:155: ERROR:  new row violates row-level security policy for table "play_documents"
BEGIN;
SET LOCAL app.tenant_id TO '00000000-0000-0000-0000-00000000000a';
INSERT INTO play_documents (tenant_id, name) VALUES ( '00000000-0000-0000-0000-00000000000b', 'document B');
ROLLBACK;

--INSERT dokumentu z tenant_id NULL jako kitchenops_app, aktualnie się nie uda bo sprawdzane jest to w policy
--WYNIK psql:/checks/rls-playground.sql:173: ERROR:  new row violates row-level security policy for table "play_documents"
BEGIN;
SET LOCAL app.tenant_id TO '00000000-0000-0000-0000-00000000000a';
INSERT INTO play_documents (tenant_id, name) VALUES (NULL, 'document C');
ROLLBACK;
--UPDATE własnego dokumentu A na tenant_id = NULL; nie uda się, policy sprawdza tenant_id przy update
--WYNIK psql:/checks/rls-playground.sql:179: ERROR:  new row violates row-level security policy for table "play_documents"
BEGIN;
SET LOCAL app.tenant_id TO '00000000-0000-0000-0000-00000000000a';
UPDATE play_documents SET tenant_id = NULL WHERE name = 'document A';
ROLLBACK;
--DELETE dokumentu UE, nie uda się ponieważ tenant_id się nie zgadza
--WYNIK DELETE 0
BEGIN;
SET LOCAL app.tenant_id TO '00000000-0000-0000-0000-00000000000a';
DELETE FROM play_documents WHERE name = 'document UE';
ROLLBACK;
RESET ROLE;
