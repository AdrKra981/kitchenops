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
            CREATE VIEW v_agent_product_usage_daily AS
                SELECT
                    sd.tenant_id,
                    sd.restaurant_id,
                    sd.sale_date,
                    rl.product_id,
                    SUM(sd.quantity * rl.quantity) AS quantity_used
                FROM sales_daily sd
                JOIN recipe_lines rl
                    ON rl.menu_item_id = sd.menu_item_id
                    AND rl.tenant_id = sd.tenant_id
                JOIN menu_items mi
                    ON mi.id = sd.menu_item_id
                    AND mi.tenant_id = sd.tenant_id
                    AND mi.restaurant_id = sd.restaurant_id
                WHERE mi.archived_at IS NULL
                GROUP BY sd.tenant_id, sd.restaurant_id, sd.sale_date, rl.product_id;
        SQL);

        DB::statement('ALTER VIEW v_agent_product_usage_daily OWNER TO kitchenops_migrator');
        DB::statement('REVOKE ALL ON v_agent_product_usage_daily FROM PUBLIC, kitchenops_app, kitchenops_seeder');
        DB::statement('GRANT SELECT ON v_agent_product_usage_daily TO ai_readonly');
    }

    /**
     * Reverse the migrations.
     */
    public function down(): void
    {
        DB::statement('DROP VIEW IF EXISTS v_agent_product_usage_daily');
    }
};
