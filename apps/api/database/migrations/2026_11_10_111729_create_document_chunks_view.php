<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Support\Facades\DB;

return new class extends Migration
{
    /**
     * Run the migrations.
     */
    public function up(): void
    {
        DB::statement(<<<'SQL'
            CREATE VIEW v_document_chunks_search AS
            SELECT c.id, c.content, c.document_id, c.chunk_index, c.embedding, c.content_tsv, d.title, d.source_url, d.scope 
            FROM document_chunks c
            JOIN documents d ON c.document_id = d.id;
        SQL);

        DB::statement('ALTER VIEW v_document_chunks_search OWNER TO kitchenops_migrator');
        DB::statement('REVOKE ALL ON v_document_chunks_search FROM PUBLIC, kitchenops_app, kitchenops_seeder');
        DB::statement('GRANT SELECT ON v_document_chunks_search TO ai_readonly');
    }

    /**
     * Reverse the migrations.
     */
    public function down(): void
    {
        DB::statement('DROP VIEW IF EXISTS v_document_chunks_search');
    }
};
