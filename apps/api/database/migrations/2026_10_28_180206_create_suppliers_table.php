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
        Schema::create('suppliers', function (Blueprint $table) {
            $table->uuid('id')->primary()->default(DB::raw('gen_random_uuid()'));
            $table->foreignUuid('tenant_id')
                ->default(DB::raw('current_tenant_id()'))
                ->constrained();
            $table->string('name');
            $table->string('vat_number')->nullable();
            $table->string('address')->nullable();
            $table->char('country_code', 2);
            $table->foreign('country_code')->references('code')->on('countries');
            $table->string('order_email')->nullable();
            $table->string('phone')->nullable();
            $table->timestampTz('archived_at')->nullable();
            $table->timestampTz('created_at')->useCurrent();
            $table->timestampTz('updated_at')->useCurrent();

            $table->unique(['tenant_id', 'id'], 'suppliers_tenant_id_id_unique');
            $table->unique(['tenant_id', 'vat_number'], 'suppliers_tenant_id_vat_number_unique');
        });


        DB::statement(<<<'SQL'
            CREATE POLICY tenant_isolation_for_suppliers ON suppliers
            USING (tenant_id = current_tenant_id())
            WITH CHECK (tenant_id = current_tenant_id());
        SQL);

        DB::statement("ALTER TABLE suppliers ENABLE ROW LEVEL SECURITY");
        DB::statement("ALTER TABLE suppliers FORCE ROW LEVEL SECURITY");

        DB::statement(<<<'SQL'
            ALTER TABLE suppliers
                ADD CONSTRAINT suppliers_vat_number_format_check CHECK (vat_number ~ '^[A-Z0-9]+$');
        SQL);
    }

    /**
     * Reverse the migrations.
     */
    public function down(): void
    {
        Schema::dropIfExists('suppliers');
    }
};
