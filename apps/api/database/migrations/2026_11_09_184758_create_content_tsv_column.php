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
        // 'simple' works for any language and keeps codes intact; we lose stemming
        // (rates ≠ rate), which the vector search leg compensates for.
        DB::statement(<<<'SQL'
            ALTER TABLE document_chunks ADD COLUMN content_tsv tsvector GENERATED ALWAYS AS (to_tsvector('simple', content)) STORED; 
        SQL);

        DB::statement(<<<'SQL'
            CREATE INDEX idx_document_chunks_content_tsv ON document_chunks USING GIN(content_tsv);
        SQL);
    }

    /**
     * Reverse the migrations.
     */
    public function down(): void
    {
        DB::statement("DROP INDEX IF EXISTS idx_document_chunks_content_tsv;");
        DB::statement("ALTER TABLE document_chunks DROP COLUMN content_tsv;");
    }
};
