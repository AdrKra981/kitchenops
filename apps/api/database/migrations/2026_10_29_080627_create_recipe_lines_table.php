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
        Schema::create('recipe_lines', function (Blueprint $table) {
            $table->uuid('id')->primary()->default(DB::raw('gen_random_uuid()'));
            $table->foreignUuid('tenant_id')
                ->default(DB::raw('current_tenant_id()'))
                ->constrained();
            $table->uuid('product_id');
            $table->uuid('menu_item_id');
            $table->foreign(['tenant_id', 'product_id'])->references(['tenant_id', 'id'])->on('products');
            $table->foreign(['tenant_id', 'menu_item_id'])->references(['tenant_id', 'id'])->on('menu_items');
            $table->decimal('quantity', 10, 3);

            $table->timestampTz('created_at')->useCurrent();
            $table->timestampTz('updated_at')->useCurrent();

            $table->unique(['tenant_id', 'product_id', 'menu_item_id'], 'recipe_lines_tenant_id_product_id_menu_item_id_unique');
            $table->unique(['tenant_id', 'id'], 'recipe_lines_tenant_id_id_unique');
        });

        DB::statement(<<<'SQL'
            CREATE POLICY tenant_isolation_for_recipe_lines ON recipe_lines
            USING (tenant_id = current_tenant_id())
            WITH CHECK (tenant_id = current_tenant_id());
        SQL);

        DB::statement(<<<'SQL'
        ALTER TABLE recipe_lines
        ADD CONSTRAINT recipe_lines_quantity_positive_check CHECK (quantity > 0);
        SQL);

        DB::statement("ALTER TABLE recipe_lines ENABLE ROW LEVEL SECURITY");
        DB::statement("ALTER TABLE recipe_lines FORCE ROW LEVEL SECURITY");
    }

    /**
     * Reverse the migrations.
     */
    public function down(): void
    {
        Schema::dropIfExists('recipe_lines');
    }
};
