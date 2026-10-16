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
        Schema::create('tenants', function (Blueprint $table) {
            $table->uuid('id')->primary()->default(DB::raw('gen_random_uuid()'));
            $table->string('name');
            $table->char('default_country_code', 2);
            $table->foreign('default_country_code')->references('code')->on('countries');
            $table->timestampTz('created_at')->useCurrent();
            $table->timestampTz('updated_at')->useCurrent();
        });

        DB::statement(<<<'SQL'
            CREATE POLICY tenant_isolation_for_tenants ON tenants
            USING (id = current_tenant_id())
            WITH CHECK (id = current_tenant_id());
        SQL);
        DB::statement("ALTER TABLE tenants ENABLE ROW LEVEL SECURITY;");
        DB::statement("ALTER TABLE tenants FORCE ROW LEVEL SECURITY;");
        DB::statement("REVOKE INSERT, DELETE ON tenants FROM kitchenops_app");
        DB::statement("REVOKE UPDATE ON tenants FROM kitchenops_app");
        // App may only rename a tenant or change its default country; id and timestamps stay immutable
        DB::statement("GRANT UPDATE (name, default_country_code) ON tenants TO kitchenops_app");
    }

    /**
     * Reverse the migrations.
     */
    public function down(): void
    {
        Schema::dropIfExists('tenants');
    }
};
