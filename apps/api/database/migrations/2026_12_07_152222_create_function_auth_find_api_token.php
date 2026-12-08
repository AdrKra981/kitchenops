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
            CREATE POLICY api_token_auth_lookup ON public.api_tokens
                FOR SELECT TO kitchenops_auth USING (true);
        SQL);
        DB::statement(<<<'SQL'
            GRANT SELECT (id, tenant_id, user_id, scopes, expires_at, revoked_at, token_hash)
                ON public.api_tokens TO kitchenops_auth;
        SQL);

        DB::statement(<<<'SQL'
            CREATE FUNCTION public.auth_find_api_token(p_token_hash text)
            RETURNS TABLE (
                id uuid, tenant_id uuid, user_id uuid, scopes text[],
                expires_at timestamptz, revoked_at timestamptz
            )
            LANGUAGE sql STABLE SECURITY DEFINER
            SET search_path = public, pg_temp
            AS $$
                SELECT t.id, t.tenant_id, t.user_id, t.scopes, t.expires_at, t.revoked_at
                FROM public.api_tokens AS t
                WHERE length(p_token_hash) = 64 AND t.token_hash = p_token_hash::char(64);
            $$;
        SQL);
        DB::statement('ALTER FUNCTION public.auth_find_api_token(text) OWNER TO kitchenops_auth');
        DB::statement('REVOKE EXECUTE ON FUNCTION public.auth_find_api_token(text) FROM PUBLIC');
        DB::statement('GRANT EXECUTE ON FUNCTION public.auth_find_api_token(text) TO kitchenops_app');
    }

    /**
     * Reverse the migrations.
     */
    public function down(): void
    {
        DB::statement('DROP FUNCTION IF EXISTS public.auth_find_api_token(text)');
        DB::statement('DROP POLICY IF EXISTS api_token_auth_lookup ON public.api_tokens');
        DB::statement(<<<'SQL'
            REVOKE SELECT (id, tenant_id, user_id, scopes, expires_at, revoked_at, token_hash)
                ON public.api_tokens FROM kitchenops_auth;
        SQL);
    }
};
