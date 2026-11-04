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
        Schema::create('document_chunks', function (Blueprint $table) {
            $table->uuid('id')->primary()->default(DB::raw('gen_random_uuid()'));
            $table->foreignUuid('document_id')->references('id')->on('documents')->onDelete('cascade');
            $table->integer('chunk_index');
            $table->text('content');
            $table->timestampTz('created_at')->useCurrent();
            $table->timestampTz('updated_at')->useCurrent();

            $table->unique(['document_id', 'chunk_index']);
        });

        DB::statement('ALTER TABLE document_chunks ADD embedding vector(1024) NOT NULL');

        DB::statement(<<<'SQL'
            CREATE INDEX document_chunks_embedding_hnsw
            ON document_chunks USING hnsw (embedding vector_cosine_ops);
        SQL);

        DB::statement(<<<'SQL'
            ALTER TABLE document_chunks ADD CONSTRAINT chk_chunk_index CHECK (chunk_index >= 0);
        SQL);

        DB::statement(<<<'SQL'
            CREATE POLICY document_chunks_select ON document_chunks FOR SELECT
            USING (EXISTS (SELECT 1 FROM documents d WHERE d.id = document_id));
        SQL);

        DB::statement(<<<'SQL'
            CREATE POLICY document_chunks_insert ON document_chunks FOR INSERT
            WITH CHECK (EXISTS (SELECT 1 FROM documents d WHERE d.id = document_id AND d.tenant_id = current_tenant_id()));
        SQL);

        DB::statement(<<<'SQL'
            CREATE POLICY document_chunks_update ON document_chunks FOR UPDATE
            USING (EXISTS (SELECT 1 FROM documents d WHERE d.id = document_id AND d.tenant_id = current_tenant_id()))
            WITH CHECK (EXISTS (SELECT 1 FROM documents d WHERE d.id = document_id AND d.tenant_id = current_tenant_id()));
        SQL);

        DB::statement(<<<'SQL'
            CREATE POLICY document_chunks_delete ON document_chunks FOR DELETE
            USING (EXISTS (SELECT 1 FROM documents d WHERE d.id = document_id AND d.tenant_id = current_tenant_id()));  
        SQL);

        DB::statement(<<<'SQL'
            ALTER TABLE document_chunks ENABLE ROW LEVEL SECURITY;
        SQL);

        DB::statement(<<<'SQL'
            ALTER TABLE document_chunks FORCE ROW LEVEL SECURITY;
        SQL);
    }

    /**
     * Reverse the migrations.
     */
    public function down(): void
    {
        Schema::dropIfExists('document_chunks');
    }
};
