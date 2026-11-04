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
        Schema::create('documents', function (Blueprint $table) {
            $table->uuid('id')->primary()->default(DB::raw('gen_random_uuid()'));
            $table->string('scope');
            $table->foreignUuid('tenant_id')
                ->nullable()
                ->default(DB::raw('current_tenant_id()'))
                ->constrained();
            $table->char('country_code', 2)->nullable();
            $table->foreign('country_code')->references('code')->on('countries');
            $table->string('title');
            $table->string('source_url')->nullable();
            $table->timestampTz('created_at')->useCurrent();
            $table->timestampTz('updated_at')->useCurrent();
        });

        DB::statement(<<<'SQL'
            ALTER TABLE documents
                ADD CONSTRAINT documents_scope_check CHECK (scope IN ('eu', 'country', 'tenant'));
        SQL);

        DB::statement(<<<'SQL'
            ALTER TABLE documents
                ADD CONSTRAINT documents_consistency_check CHECK (
                    (scope = 'eu'      AND tenant_id IS NULL     AND country_code IS NULL)
                    OR (scope = 'country' AND tenant_id IS NULL     AND country_code IS NOT NULL)
                    OR (scope = 'tenant'  AND tenant_id IS NOT NULL)
                );
        SQL);

        DB::statement(<<<'SQL'
            CREATE POLICY documents_select ON documents FOR SELECT
            USING (
                scope = 'eu'
                OR (scope = 'tenant' AND tenant_id = current_tenant_id())
                OR (scope = 'country' AND country_code IN (
                    SELECT country_code FROM restaurants WHERE tenant_id = current_tenant_id()
                ))
            );
        SQL);

        DB::statement(<<<'SQL'
            CREATE POLICY documents_insert ON documents FOR INSERT
            WITH CHECK (tenant_id = current_tenant_id());
        SQL);

        DB::statement(<<<'SQL'
            CREATE POLICY documents_update ON documents FOR UPDATE
                USING      (tenant_id = current_tenant_id())
                WITH CHECK (tenant_id = current_tenant_id());
        SQL);

        DB::statement(<<<'SQL'
            CREATE POLICY documents_delete ON documents FOR DELETE
                USING (tenant_id = current_tenant_id());
        SQL);

        DB::statement("ALTER TABLE documents ENABLE ROW LEVEL SECURITY");
        DB::statement("ALTER TABLE documents FORCE ROW LEVEL SECURITY");
    }

    /**
     * Reverse the migrations.
     */
    public function down(): void
    {
        Schema::dropIfExists('documents');
    }
};
