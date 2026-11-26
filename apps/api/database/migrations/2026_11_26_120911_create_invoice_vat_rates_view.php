<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Support\Facades\DB;

return new class extends Migration
{
    /**
     * Run the migrations.
     */
    public function up(): void
    {
        DB::statement(<<<'SQL'
            CREATE OR REPLACE VIEW v_invoice_suppliers AS
                SELECT id, tenant_id, name, vat_number, archived_at, country_code
                FROM suppliers;
        SQL);

        DB::statement(<<<'SQL'
            CREATE VIEW v_invoice_vat_rates AS 
                SELECT country_code, rate, valid_from, valid_to
                FROM vat_rates;
        SQL);

        DB::statement('ALTER VIEW v_invoice_vat_rates OWNER TO kitchenops_migrator');
        DB::statement('REVOKE ALL ON v_invoice_vat_rates FROM PUBLIC, kitchenops_app, kitchenops_seeder');
        DB::statement('GRANT SELECT ON v_invoice_vat_rates TO ai_readonly');
    }

    /**
     * Reverse the migrations.
     */
    public function down(): void
    {
        DB::statement('DROP VIEW IF EXISTS v_invoice_vat_rates');
        DB::statement('DROP VIEW IF EXISTS v_invoice_suppliers');
        DB::statement(<<<'SQL'
            CREATE VIEW v_invoice_suppliers AS
                SELECT id, tenant_id, name, vat_number, archived_at
                FROM suppliers;
        SQL);
        DB::statement('ALTER VIEW v_invoice_suppliers OWNER TO kitchenops_migrator');
        DB::statement('REVOKE ALL ON v_invoice_suppliers FROM PUBLIC, kitchenops_app, kitchenops_seeder');
        DB::statement('GRANT SELECT ON v_invoice_suppliers TO ai_readonly');
    }
};
