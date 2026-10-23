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
            CREATE OR REPLACE VIEW v_stock_levels AS
                SELECT 
                    t.id AS tenant_id,
                    t.name AS tenant_name,
                    r.id AS restaurant_id,
                    r.name AS restaurant_name,
                    p.id AS product_id,
                    p.name AS product_name,
                    p.unit AS product_unit,
                    s.quantity AS current_stock,
                    s.updated_at AS stock_updated_at
                FROM stock s
                    JOIN products p ON p.id = s.product_id
                    JOIN restaurants r ON r.id = s.restaurant_id
                    JOIN tenants t ON t.id = r.tenant_id;
        SQL);

        DB::statement("GRANT SELECT ON v_stock_levels TO ai_readonly;");
        DB::statement("REVOKE ALL ON v_stock_levels FROM kitchenops_app, kitchenops_seeder;");
    }

    /**
     * Reverse the migrations.
     */
    public function down(): void
    {
        DB::statement('DROP VIEW IF EXISTS v_stock_levels;');
    }
};
