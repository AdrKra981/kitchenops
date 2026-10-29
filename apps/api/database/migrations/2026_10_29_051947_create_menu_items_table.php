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
        Schema::create('menu_items', function (Blueprint $table) {
            $table->uuid('id')->primary()->default(DB::raw('gen_random_uuid()'));
            $table->foreignUuid('tenant_id')
                ->default(DB::raw('current_tenant_id()'))
                ->constrained();
            $table->uuid('restaurant_id');
            $table->foreign(['tenant_id', 'restaurant_id'])->references(['tenant_id', 'id'])->on('restaurants');
            $table->string('name');
            $table->decimal('price', 10, 2);
            $table->timestampTz('archived_at')->nullable();
            $table->timestampTz('created_at')->useCurrent();
            $table->timestampTz('updated_at')->useCurrent();

            $table->unique(['tenant_id', 'restaurant_id', 'id'], 'menu_items_tenant_id_restaurant_id_id_unique');
            $table->unique(['tenant_id', 'id'], 'menu_items_tenant_id_id_unique');
        });

        DB::statement(<<<'SQL'
            ALTER TABLE menu_items
                ADD CONSTRAINT menu_items_price_non_negative_check CHECK (price >= 0);
        SQL);

        DB::statement(<<<'SQL'
            CREATE UNIQUE INDEX menu_items_restaurant_id_name_lower_unique
                ON menu_items (restaurant_id, lower(name));
        SQL);

        DB::statement(<<<'SQL'
            CREATE POLICY tenant_isolation_for_menu_items ON menu_items
            USING (tenant_id = current_tenant_id())
            WITH CHECK (tenant_id = current_tenant_id());
        SQL);

        DB::statement("ALTER TABLE menu_items ENABLE ROW LEVEL SECURITY");
        DB::statement("ALTER TABLE menu_items FORCE ROW LEVEL SECURITY");
    }

    /**
     * Reverse the migrations.
     */
    public function down(): void
    {
        Schema::dropIfExists('menu_items');
    }
};
