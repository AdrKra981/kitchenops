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
        Schema::create('api_tokens', function (Blueprint $table) {
            $table->uuid('id')->primary()->default(DB::raw('gen_random_uuid()'));
            $table->foreignUuid('tenant_id')
                ->default(DB::raw('current_tenant_id()'))
                ->constrained();
            $table->uuid('user_id');
            $table->string('name');
            $table->string('token_prefix');
            $table->char('token_hash', 64)->unique();
            $table->timestampTz('expires_at');
            $table->timestampTz('last_used_at')->nullable();
            $table->timestampTz('revoked_at')->nullable();
            $table->timestampTz('created_at')->useCurrent();
            $table->timestampTz('updated_at')->useCurrent();

            $table->index(['tenant_id', 'user_id']);

            $table->foreign(['tenant_id', 'user_id'])
                ->references(['tenant_id', 'id'])->on('users')
                ->cascadeOnDelete();
        });

        DB::statement(<<<'SQL'
            ALTER TABLE api_tokens
                ADD COLUMN scopes text[] NOT NULL,
                ADD CONSTRAINT api_tokens_token_hash_check CHECK (token_hash ~ '^[0-9a-f]{64}$'),
                ADD CONSTRAINT api_tokens_scopes_check CHECK (
                    cardinality(scopes) > 0 AND scopes <@ ARRAY['stock:read','documents:read','orders:propose']
                ),
                ADD CONSTRAINT api_tokens_expires_at_check CHECK (
                    expires_at > created_at AND expires_at <= created_at + interval '90 days'
                );
        SQL);

        DB::statement(<<<'SQL'
            CREATE POLICY tenant_isolation_for_api_tokens ON api_tokens
                USING (tenant_id = current_tenant_id())
                WITH CHECK (tenant_id = current_tenant_id());
        SQL);
        DB::statement('ALTER TABLE api_tokens ENABLE ROW LEVEL SECURITY');
        DB::statement('ALTER TABLE api_tokens FORCE ROW LEVEL SECURITY');

        DB::statement('REVOKE UPDATE, DELETE ON api_tokens FROM kitchenops_app');
        DB::statement('GRANT UPDATE (last_used_at, revoked_at, updated_at) ON api_tokens TO kitchenops_app');
    }

    /**
     * Reverse the migrations.
     */
    public function down(): void
    {
        Schema::dropIfExists('api_tokens');
    }
};
