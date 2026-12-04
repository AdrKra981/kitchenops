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
        Schema::create('purchase_order_lines', function (Blueprint $table) {
            $table->uuid('id')->primary()->default(DB::raw('gen_random_uuid()'));
            $table->foreignUuid('tenant_id')
                ->default(DB::raw('current_tenant_id()'))
                ->constrained();
            $table->uuid('purchase_order_id');
            $table->uuid('product_id');
            $table->decimal('quantity', 10, 3);
            $table->decimal('unit_price', 12, 4);
            $table->timestampTz('created_at')->useCurrent();
            $table->timestampTz('updated_at')->useCurrent();

            $table->foreign(['tenant_id', 'purchase_order_id'])
                ->references(['tenant_id', 'id'])->on('purchase_orders')->cascadeOnDelete();
            $table->foreign(['tenant_id', 'product_id'])->references(['tenant_id', 'id'])->on('products');
            $table->unique(['tenant_id', 'purchase_order_id', 'product_id'], 'purchase_order_lines_order_product_unique');
            $table->unique(['tenant_id', 'id']);
        });

        DB::statement(<<<'SQL'
            ALTER TABLE purchase_order_lines
                ADD CONSTRAINT purchase_order_lines_quantity_positive CHECK (quantity > 0),
                ADD CONSTRAINT purchase_order_lines_unit_price_positive CHECK (unit_price > 0);
        SQL);

        DB::statement(<<<'SQL'
            CREATE POLICY tenant_isolation_for_purchase_order_lines ON purchase_order_lines
                USING (tenant_id = current_tenant_id())
                WITH CHECK (tenant_id = current_tenant_id());
        SQL);
        DB::statement('ALTER TABLE purchase_order_lines ENABLE ROW LEVEL SECURITY');
        DB::statement('ALTER TABLE purchase_order_lines FORCE ROW LEVEL SECURITY');
    }

    /**
     * Reverse the migrations.
     */
    public function down(): void
    {
        Schema::dropIfExists('purchase_order_lines');
    }
};
