<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Schema;

return new class extends Migration
{
    /**
     * Run the migrations.
     */
    public function up(): void
    {
        Schema::create('sales_daily', function (Blueprint $table) {
            $table->uuid('id')->primary()->default(DB::raw('gen_random_uuid()'));
            $table->foreignUuid('tenant_id')
                ->default(DB::raw('current_tenant_id()'))
                ->constrained();
            $table->uuid('restaurant_id');
            $table->uuid('menu_item_id');
            $table->foreign(['tenant_id', 'restaurant_id', 'menu_item_id'])
                ->references(['tenant_id', 'restaurant_id', 'id'])
                ->on('menu_items');
            $table->date('sale_date');
            $table->integer('quantity');
            $table->decimal('revenue', 10, 2);
            $table->timestampTz('created_at')->useCurrent();
            $table->timestampTz('updated_at')->useCurrent();

            $table->unique(['tenant_id', 'restaurant_id', 'sale_date', 'menu_item_id'], 'sales_daily_restaurant_day_item_unique');
            $table->unique(['tenant_id', 'id'], 'sales_daily_tenant_id_id_unique');
        });

        DB::statement(<<<'SQL'
            CREATE POLICY tenant_isolation_for_sales_daily ON sales_daily
            USING (tenant_id = current_tenant_id())
            WITH CHECK (tenant_id = current_tenant_id());
        SQL);

        DB::statement(<<<'SQL'
            ALTER TABLE sales_daily
                ADD CONSTRAINT sales_daily_quantity_positive_check CHECK (quantity > 0);
        SQL);

        DB::statement(<<<'SQL'
            ALTER TABLE sales_daily
                ADD CONSTRAINT sales_daily_revenue_non_negative_check CHECK (revenue >= 0);
        SQL);

        DB::statement("ALTER TABLE sales_daily ENABLE ROW LEVEL SECURITY");
        DB::statement("ALTER TABLE sales_daily FORCE ROW LEVEL SECURITY");
    }

    /**
     * Reverse the migrations.
     */
    public function down(): void
    {
        Schema::dropIfExists('sales_daily');
    }
};
