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
        Schema::create('stock', function (Blueprint $table) {
            $table->uuid('id')->primary()->default(DB::raw('gen_random_uuid()'));
            $table->foreignUuid('tenant_id')
                ->default(DB::raw('current_tenant_id()'))
                ->constrained();
            $table->uuid('restaurant_id');
            $table->uuid('product_id');
            // Composite FKs keep stock rows in the same tenant as the referenced restaurant/product;
            // a plain FK would bypass RLS and accept another tenant's restaurant_id.
            $table->foreign(['tenant_id', 'restaurant_id'])->references(['tenant_id', 'id'])->on('restaurants');
            $table->foreign(['tenant_id', 'product_id'])->references(['tenant_id', 'id'])->on('products');
            $table->decimal('quantity', 12, 3);
            $table->timestampTz('created_at')->useCurrent();
            $table->timestampTz('updated_at')->useCurrent();

            $table->unique(['restaurant_id', 'product_id'], 'stock_restaurant_id_product_id_unique');
        });


        DB::statement(<<<'SQL'
            ALTER TABLE stock
                ADD CONSTRAINT stock_quantity_check CHECK (
                    quantity >= 0
                );
        SQL);
        DB::statement(<<<'SQL'
            CREATE POLICY tenant_isolation_for_stock ON stock
            USING (tenant_id = current_tenant_id())
            WITH CHECK (tenant_id = current_tenant_id());
        SQL);
        DB::statement("ALTER TABLE stock ENABLE ROW LEVEL SECURITY");
        DB::statement("ALTER TABLE stock FORCE ROW LEVEL SECURITY");
    }

    /**
     * Reverse the migrations.
     */
    public function down(): void
    {
        Schema::dropIfExists('stock');
    }
};
