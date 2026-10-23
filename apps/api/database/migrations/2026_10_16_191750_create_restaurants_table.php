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
        Schema::create('restaurants', function (Blueprint $table) {
            $table->uuid('id')->primary()->default(DB::raw('gen_random_uuid()'));
            $table->foreignUuid('tenant_id')
                ->default(DB::raw('current_tenant_id()'))
                ->constrained();
            $table->string('name');
            $table->char('country_code', 2);
            $table->foreign('country_code')->references('code')->on('countries');
            $table->timestampTz('created_at')->useCurrent();
            $table->timestampTz('updated_at')->useCurrent();
            // (tenant_id, id) is unique anyway because id is the PK; this constraint exists
            // so child tables can reference (tenant_id, restaurant_id) and stay in the same tenant.
            $table->unique(['tenant_id', 'id'], 'restaurants_tenant_id_id_unique');
        });

        DB::statement(<<<'SQL'
            CREATE POLICY tenant_isolation_for_restaurants ON restaurants
            USING (tenant_id = current_tenant_id())
            WITH CHECK (tenant_id = current_tenant_id());
        SQL);
        DB::statement("ALTER TABLE restaurants ENABLE ROW LEVEL SECURITY");
        DB::statement("ALTER TABLE restaurants FORCE ROW LEVEL SECURITY");
    }

    /**
     * Reverse the migrations.
     */
    public function down(): void
    {
        Schema::dropIfExists('restaurants');
    }
};
