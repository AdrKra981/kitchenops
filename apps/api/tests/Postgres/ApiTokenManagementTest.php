<?php

namespace Tests\Postgres;

use App\Auth\Scopes;
use Firebase\JWT\JWT;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Str;
use Illuminate\Testing\TestResponse;
use Tests\Concerns\IssuesAiServiceTokens;
use Tests\TestCase;

/**
 * Creating, listing and revoking personal access tokens (ADR-015) as kitchenops_app under RLS.
 * The database is shared with local development, so the fixture user may own real tokens (e.g. from MCP testing):
 * each test acts as a fresh tenant-A user and inserts a second one as a colleague. Each test is rolled back.
 */
class ApiTokenManagementTest extends TestCase
{
    use IssuesAiServiceTokens;

    private const TENANT_A = '00000000-0000-0000-0000-00000000000a';
    private const TENANT_B = '00000000-0000-0000-0000-00000000000b';
    private const USER_B = '00000000-0000-0000-0000-0000000000d2';
    private const MAX_ACTIVE = 10;
    private const ISO_UTC = '/\A\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z\z/';

    private static ?string $userPrivateKey = null;
    private string $userPublicKeyPath;
    private bool $pgsqlReady = false;
    private string $me;
    private string $colleague;

    protected function setUp(): void
    {
        parent::setUp();

        config(['database.default' => 'pgsql_testing']);
        try {
            DB::connection()->getPdo();
        } catch (\Throwable $e) {
            if (getenv('REQUIRE_PGSQL_TESTS')) {
                throw $e;
            }
            $this->markTestSkipped('Postgres not reachable: ' . $e->getMessage());
        }
        DB::beginTransaction();
        $this->pgsqlReady = true;

        self::$userPrivateKey ??= self::generatePrivateKey();
        $this->userPublicKeyPath = tempnam(sys_get_temp_dir(), 'user_pub_');
        file_put_contents($this->userPublicKeyPath, openssl_pkey_get_details(openssl_pkey_get_private(self::$userPrivateKey))['key']);
        config([
            'jwt.public_key_path' => $this->userPublicKeyPath,
            'jwt.issuer' => 'kitchenops-api',
            'jwt.api_audience' => 'kitchenops-api',
            'jwt.leeway' => 5,
        ]);

        DB::select("SELECT set_config('app.tenant_id', ?, true)", [self::TENANT_A]);
        $this->me = $this->insertUser('Me');
        $this->colleague = $this->insertUser('Colleague');
    }

    private function insertUser(string $name): string
    {
        $id = (string) Str::uuid();
        DB::table('users')->insert([
            'id' => $id,
            'name' => $name,
            'email' => strtolower($name) . "-{$id}@tenant-a.example.com",
            'password' => bcrypt('irrelevant'),
        ]);

        return $id;
    }

    protected function tearDown(): void
    {
        if ($this->pgsqlReady) {
            while (DB::transactionLevel() > 0) {
                DB::rollBack();
            }
            @unlink($this->userPublicKeyPath);
        }

        parent::tearDown();
    }

    private function jwt(?string $userId = null, string $tenantId = self::TENANT_A, array $scopes = Scopes::ALL): string
    {
        $userId ??= $this->me;
        $now = time();

        return JWT::encode([
            'iss' => 'kitchenops-api', 'aud' => ['kitchenops-api', 'kitchenops-ai'],
            'sub' => $userId, 'tenant_id' => $tenantId, 'scope' => implode(' ', $scopes),
            'iat' => $now, 'nbf' => $now, 'exp' => $now + 900,
        ], self::$userPrivateKey, 'RS256');
    }

    private function auth(?string $jwt = null): array
    {
        return ['Authorization' => 'Bearer ' . ($jwt ?? $this->jwt())];
    }

    private function create(array $body = [], ?string $jwt = null): TestResponse
    {
        return $this->postJson('/api/tokens', $body + ['name' => 'Claude Desktop', 'scopes' => ['stock:read']], $this->auth($jwt));
    }

    private function storedRow(string $id): ?object
    {
        DB::select("SELECT set_config('app.tenant_id', ?, true)", [self::TENANT_A]);

        return DB::table('api_tokens')->where('id', $id)->first();
    }

    public function test_create_returns_the_secret_once_and_stores_only_its_hash(): void
    {
        $response = $this->create(['scopes' => ['stock:read', 'orders:propose'], 'expires_in_days' => 7])
            ->assertCreated()
            ->assertJson(['name' => 'Claude Desktop', 'scopes' => ['stock:read', 'orders:propose']]);

        $token = $response->json('token');
        $this->assertMatchesRegularExpression('/\Akops_[0-9a-f]{64}\z/', $token);
        $this->assertSame(substr($token, 0, 12), $response->json('token_prefix'));
        $this->assertMatchesRegularExpression(self::ISO_UTC, $response->json('expires_at'));

        $row = $this->storedRow($response->json('id'));
        $this->assertSame(hash('sha256', $token), $row->token_hash);
        $this->assertSame($this->me, $row->user_id);
        $this->assertStringNotContainsString($token, json_encode($row));
    }

    public function test_default_lifetime_is_30_days(): void
    {
        $row = $this->storedRow($this->create()->assertCreated()->json('id'));

        $days = (strtotime($row->expires_at) - strtotime($row->created_at)) / 86400;
        $this->assertEqualsWithDelta(30, $days, 0.01);
    }

    public function test_listing_never_shows_secrets_and_only_shows_own_tokens(): void
    {
        $mine = $this->create()->json('id');
        $theirs = $this->create(jwt: $this->jwt($this->colleague))->json('id');

        $list = $this->getJson('/api/tokens', $this->auth())->assertOk()->json();

        $this->assertSame([$mine], array_column($list, 'id'));
        $this->assertSame(['stock:read'], $list[0]['scopes']);
        $this->assertArrayNotHasKey('token_hash', $list[0]);
        $this->assertArrayNotHasKey('token', $list[0]);
        $this->assertNotContains($theirs, array_column($list, 'id'));
        $this->assertMatchesRegularExpression(self::ISO_UTC, $list[0]['expires_at']);
        $this->assertNull($list[0]['last_used_at']);
        $this->assertNull($list[0]['revoked_at']);
    }

    public function test_revoke_is_idempotent(): void
    {
        $id = $this->create()->json('id');

        $this->deleteJson("/api/tokens/{$id}", [], $this->auth())->assertNoContent();
        $revokedAt = $this->storedRow($id)->revoked_at;
        $this->deleteJson("/api/tokens/{$id}", [], $this->auth())->assertNoContent();

        $this->assertNotNull($revokedAt);
        $this->assertSame($revokedAt, $this->storedRow($id)->revoked_at);

        $listed = $this->getJson('/api/tokens', $this->auth())->assertOk()->json('0.revoked_at');
        $this->assertMatchesRegularExpression(self::ISO_UTC, $listed);
    }

    public function test_colleague_token_looks_like_it_does_not_exist(): void
    {
        $theirs = $this->create(jwt: $this->jwt($this->colleague))->json('id');

        $hidden = $this->deleteJson("/api/tokens/{$theirs}", [], $this->auth());
        $missing = $this->deleteJson('/api/tokens/' . Str::uuid(), [], $this->auth());

        $hidden->assertNotFound();
        $missing->assertNotFound();
        // Compare only the message: with APP_DEBUG the body also carries a trace that differs by the test's own line.
        $this->assertSame($missing->json('message'), $hidden->json('message'));
        $this->assertNull($this->storedRow($theirs)->revoked_at);
        $this->deleteJson('/api/tokens/not-a-uuid', [], $this->auth())->assertNotFound();
    }

    public function test_other_tenant_cannot_see_or_revoke(): void
    {
        $id = $this->create()->json('id');

        $this->getJson('/api/tokens', $this->auth($this->jwt(self::USER_B, self::TENANT_B)))->assertOk()->assertExactJson([]);
        $this->deleteJson("/api/tokens/{$id}", [], $this->auth($this->jwt(self::USER_B, self::TENANT_B)))->assertNotFound();
        $this->assertNull($this->storedRow($id)->revoked_at);
    }

    public function test_exchanged_jwt_without_tokens_manage_gets_403_everywhere(): void
    {
        $patJwt = $this->jwt(scopes: Scopes::PERSONAL_TOKEN);
        $id = $this->create()->json('id');

        $this->create(jwt: $patJwt)->assertForbidden();
        $this->getJson('/api/tokens', $this->auth($patJwt))->assertForbidden();
        $this->deleteJson("/api/tokens/{$id}", [], $this->auth($patJwt))->assertForbidden();
    }

    public function test_forbidden_comes_before_validation(): void
    {
        $patJwt = $this->jwt(scopes: Scopes::PERSONAL_TOKEN);

        $this->postJson('/api/tokens', ['scopes' => ['orders:approve']], $this->auth($patJwt))->assertForbidden();
    }

    public function test_token_without_scope_claim_has_no_permissions(): void
    {
        $now = time();
        $legacy = JWT::encode([
            'iss' => 'kitchenops-api', 'aud' => ['kitchenops-api'], 'sub' => $this->me, 'tenant_id' => self::TENANT_A,
            'iat' => $now, 'nbf' => $now, 'exp' => $now + 900,
        ], self::$userPrivateKey, 'RS256');

        $this->getJson('/api/tokens', $this->auth($legacy))->assertForbidden();
    }

    public function test_invalid_bodies_are_rejected(): void
    {
        $cases = [
            'approval scope' => ['scopes' => ['orders:approve']],
            'token management scope' => ['scopes' => ['tokens:manage']],
            'empty scopes' => ['scopes' => []],
            'duplicate scope' => ['scopes' => ['stock:read', 'stock:read']],
            'too long lifetime' => ['expires_in_days' => 91],
            'zero lifetime' => ['expires_in_days' => 0],
            'empty name' => ['name' => ''],
            'long name' => ['name' => str_repeat('x', 101)],
        ];

        foreach ($cases as $label => $body) {
            $this->create($body)->assertStatus(422);
        }
        $this->getJson('/api/tokens', $this->auth())->assertExactJson([]);
    }

    public function test_validation_errors_are_json_even_without_accept_header(): void
    {
        $this->post('/api/tokens', ['name' => 'x', 'scopes' => ['orders:approve']], $this->auth())
            ->assertStatus(422)
            ->assertJsonStructure(['message', 'errors' => ['scopes.0']]);
    }

    public function test_active_tokens_per_user_are_capped(): void
    {
        for ($i = 0; $i < self::MAX_ACTIVE; $i++) {
            $this->create(['name' => "token {$i}"])->assertCreated();
        }

        $this->create(['name' => 'one too many'])->assertStatus(422);

        $first = $this->getJson('/api/tokens', $this->auth())->json('0.id');
        $this->deleteJson("/api/tokens/{$first}", [], $this->auth())->assertNoContent();
        $this->create(['name' => 'after revoking one'])->assertCreated();
    }
}
