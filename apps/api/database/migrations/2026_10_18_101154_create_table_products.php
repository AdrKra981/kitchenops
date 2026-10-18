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
        Schema::create('products', function (Blueprint $table) {
            $table->uuid('id')->primary()->default(DB::raw('gen_random_uuid()'));
            $table->foreignUuid('tenant_id')
                ->default(DB::raw('current_tenant_id()'))
                ->constrained();
            $table->string('name');
            $table->string('unit');
            $table->timestampTz('created_at')->useCurrent();
            $table->timestampTz('updated_at')->useCurrent();

            $table->unique(['tenant_id', 'id'], 'products_tenant_id_id_unique');
            $table->unique(['tenant_id', 'name'], 'products_tenant_id_name_unique');
        });

        DB::statement(<<<'SQL'
            ALTER TABLE products
                ADD CONSTRAINT products_unit_check CHECK (unit IN ('kg', 'l', 'piece'));
        SQL);
        DB::statement(<<<'SQL'
            CREATE POLICY tenant_isolation_for_products ON products
            USING (tenant_id = current_tenant_id())
            WITH CHECK (tenant_id = current_tenant_id());
        SQL);
        DB::statement("ALTER TABLE products ENABLE ROW LEVEL SECURITY");
        DB::statement("ALTER TABLE products FORCE ROW LEVEL SECURITY");
    }

    /**
     * Reverse the migrations.
     */
    public function down(): void
    {
        Schema::dropIfExists('products');
    }
};
