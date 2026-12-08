<?php

namespace Tests\Postgres;

use Firebase\JWT\JWT;
use Firebase\JWT\Key;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Log;
use Illuminate\Support\Str;
use Illuminate\Testing\TestResponse;
use Tests\Concerns\IssuesAiServiceTokens;
use Tests\TestCase;

/**
 * PAT -> JWT exchange (ADR-015) against Postgres as kitchenops_app; tokens inserted directly, each test rolled back.
 */
class ApiTokenExchangeTest extends TestCase
{
    use IssuesAiServiceTokens;

    private const TENANT_A = '00000000-0000-0000-0000-00000000000a';
    private const USER_A = '00000000-0000-0000-0000-0000000000d1';
    private const URI = '/api/tokens/exchange';

    private static ?string $jwtPrivateKey = null;
    private string $jwtPrivateKeyPath;
    private bool $pgsqlReady = false;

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

        self::$jwtPrivateKey ??= self::generatePrivateKey();
        $this->jwtPrivateKeyPath = tempnam(sys_get_temp_dir(), 'jwt_priv_');
        file_put_contents($this->jwtPrivateKeyPath, self::$jwtPrivateKey);
        config([
            'jwt.private_key_path' => $this->jwtPrivateKeyPath,
            'jwt.issuer' => 'kitchenops-api',
            'jwt.audiences' => ['kitchenops-api', 'kitchenops-ai'],
            'jwt.api_audience' => 'kitchenops-api',
            'jwt.ttl' => 900,
        ]);
    }

    protected function tearDown(): void
    {
        if ($this->pgsqlReady) {
            while (DB::transactionLevel() > 0) {
                DB::rollBack();
            }
            @unlink($this->jwtPrivateKeyPath);
        }

        parent::tearDown();
    }

    /**
     * Inserts a token as kitchenops_app. The app may set created_at on INSERT (only UPDATE is column-restricted),
     * which is how expired tokens are created without breaking the 90-day check.
     *
     * @return array{0: string, 1: string} [plain token, id]
     */
    private function insertToken(
        array $scopes = ['stock:read', 'orders:propose'],
        string $expiresIn = '30 days',
        bool $revoked = false,
        string $createdAgo = '0 seconds',
    ): array {
        DB::select("SELECT set_config('app.tenant_id', ?, true)", [self::TENANT_A]);
        $plain = 'kops_' . bin2hex(random_bytes(32));
        $id = (string) Str::uuid();
        DB::insert(
            "INSERT INTO api_tokens (id, user_id, name, token_prefix, token_hash, scopes, created_at, expires_at, revoked_at)
             VALUES (?, ?, 'test', ?, ?, ?::text[], now() - ?::interval, now() + ?::interval, CASE WHEN ? THEN now() END)",
            [$id, self::USER_A, substr($plain, 0, 12), hash('sha256', $plain), '{' . implode(',', $scopes) . '}',
                $createdAgo, $expiresIn, $revoked]
        );

        return [$plain, $id];
    }

    private function exchange(?string $token): TestResponse
    {
        return $this->postJson(self::URI, [], $token === null ? [] : ['Authorization' => "Bearer {$token}"]);
    }

    private function decode(string $jwt): object
    {
        $public = openssl_pkey_get_details(openssl_pkey_get_private(self::$jwtPrivateKey))['key'];

        return JWT::decode($jwt, new Key($public, 'RS256'));
    }

    private function lastUsedAt(string $id): ?string
    {
        DB::select("SELECT set_config('app.tenant_id', ?, true)", [self::TENANT_A]);

        return DB::table('api_tokens')->where('id', $id)->value('last_used_at');
    }

    public function test_valid_token_yields_short_jwt_with_token_scopes_and_id(): void
    {
        [$plain, $id] = $this->insertToken(['stock:read', 'orders:propose']);

        $response = $this->exchange($plain)->assertOk()->assertJson(['token_type' => 'Bearer']);
        $claims = $this->decode($response->json('token'));

        $this->assertSame('stock:read orders:propose', $claims->scope);
        $this->assertSame($id, $claims->token_id);
        $this->assertSame(self::USER_A, $claims->sub);
        $this->assertSame(self::TENANT_A, $claims->tenant_id);
        $this->assertSame(['kitchenops-api', 'kitchenops-ai'], $claims->aud);
        $this->assertLessThanOrEqual(300, $claims->exp - $claims->iat);
        $this->assertSame($claims->exp - $claims->iat, $response->json('expires_in'));
        $this->assertNotNull($this->lastUsedAt($id));
    }

    public function test_exchanged_jwt_never_outlives_the_token(): void
    {
        [$plain] = $this->insertToken(expiresIn: '90 seconds');

        $claims = $this->decode($this->exchange($plain)->assertOk()->json('token'));

        $this->assertLessThanOrEqual(90, $claims->exp - $claims->iat);
        $this->assertGreaterThan(0, $claims->exp - $claims->iat);
    }

    public function test_revoked_token_is_rejected_with_code_and_warning(): void
    {
        Log::spy();
        [$plain, $id] = $this->insertToken(revoked: true);

        $this->exchange($plain)->assertUnauthorized()->assertJson(['code' => 'token_revoked']);

        Log::shouldHaveReceived('warning')->withArgs(fn ($message, $context = []) => ($context['token_id'] ?? null) === $id);
        $this->assertNull($this->lastUsedAt($id));
    }

    public function test_expired_token_is_rejected_with_code(): void
    {
        [$plain, $id] = $this->insertToken(expiresIn: '-1 day', createdAgo: '40 days');

        $this->exchange($plain)->assertUnauthorized()->assertJson(['code' => 'token_expired']);
        $this->assertNull($this->lastUsedAt($id));
    }

    public function test_revoked_and_expired_token_reports_revocation(): void
    {
        Log::spy();
        [$plain, $id] = $this->insertToken(expiresIn: '-1 day', revoked: true, createdAgo: '40 days');

        $this->exchange($plain)->assertUnauthorized()->assertJson(['code' => 'token_revoked']);
        Log::shouldHaveReceived('warning');
    }

    public function test_unknown_malformed_and_missing_tokens_get_the_same_generic_401(): void
    {
        $responses = [
            $this->exchange('kops_' . str_repeat('0', 64)),
            $this->exchange('kops_' . str_repeat('A', 64)),
            $this->exchange('not-a-token'),
            $this->exchange(null),
        ];

        foreach ($responses as $response) {
            $response->assertUnauthorized()->assertExactJson(['message' => 'Invalid authentication credentials']);
        }
    }

    public function test_exchanged_jwt_cannot_be_used_where_tokens_are_managed_or_orders_approved(): void
    {
        [$plain] = $this->insertToken(['stock:read', 'documents:read', 'orders:propose']);

        $claims = $this->decode($this->exchange($plain)->json('token'));

        $this->assertNotContains('tokens:manage', explode(' ', $claims->scope));
        $this->assertNotContains('orders:approve', explode(' ', $claims->scope));
    }

    public function test_login_and_exchange_have_separate_rate_limits(): void
    {
        for ($i = 0; $i < 6; $i++) {
            $this->exchange('not-a-token')->assertUnauthorized();
        }
        $this->postJson('/api/login', ['email' => 'nobody@example.com', 'password' => 'x'])->assertUnauthorized();

        for ($i = 0; $i < 4; $i++) {
            $this->postJson('/api/login', ['email' => 'nobody@example.com', 'password' => 'x']);
        }
        $this->postJson('/api/login', ['email' => 'nobody@example.com', 'password' => 'x'])->assertStatus(429);
        $this->exchange('not-a-token')->assertUnauthorized();
    }
}
