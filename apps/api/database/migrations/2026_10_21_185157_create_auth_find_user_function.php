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
            CREATE OR REPLACE FUNCTION auth_find_user(p_email text)
            RETURNS TABLE (id uuid, tenant_id uuid, password text)
            LANGUAGE sql STABLE SECURITY DEFINER
            SET search_path = public, pg_temp
            AS $$
            SELECT u.id, u.tenant_id, u.password
            FROM users u
            WHERE lower(u.email) = lower(p_email);
            $$;
        SQL);

        DB::statement('ALTER FUNCTION auth_find_user(text) OWNER TO kitchenops_auth;');
        DB::statement('REVOKE EXECUTE ON FUNCTION auth_find_user(text) FROM PUBLIC;');
        DB::statement('GRANT EXECUTE ON FUNCTION auth_find_user(text) TO kitchenops_app');
    }

    /**
     * Reverse the migrations.
     */
    public function down(): void
    {
        DB::statement('DROP FUNCTION IF EXISTS auth_find_user(text);');
    }
};
