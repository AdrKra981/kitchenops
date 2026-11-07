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
            CREATE VIEW v_invoice_suppliers AS
                SELECT id, tenant_id, name, vat_number, archived_at
                FROM suppliers;
        SQL);

        DB::statement(<<<'SQL'
            CREATE VIEW v_invoice_supplier_prices AS
                SELECT
                    sp.tenant_id,
                    sp.supplier_id,
                    sp.product_id,
                    p.name AS product_name,
                    p.unit AS product_unit,
                    sp.currency,
                    sp.price,
                    sp.valid_from,
                    sp.valid_to
                FROM supplier_prices sp
                JOIN products p
                    ON p.id = sp.product_id
                    AND p.tenant_id = sp.tenant_id;
        SQL);

        // The view owner must remain subject to FORCE RLS on the source tables.
        DB::statement('ALTER VIEW v_invoice_suppliers OWNER TO kitchenops_migrator');
        DB::statement('ALTER VIEW v_invoice_supplier_prices OWNER TO kitchenops_migrator');
        DB::statement('REVOKE ALL ON v_invoice_suppliers, v_invoice_supplier_prices FROM PUBLIC, kitchenops_app, kitchenops_seeder');
        DB::statement('GRANT SELECT ON v_invoice_suppliers, v_invoice_supplier_prices TO ai_readonly');
    }

    /**
     * Reverse the migrations.
     */
    public function down(): void
    {
        DB::statement('DROP VIEW IF EXISTS v_invoice_supplier_prices');
        DB::statement('DROP VIEW IF EXISTS v_invoice_suppliers');
    }
};
