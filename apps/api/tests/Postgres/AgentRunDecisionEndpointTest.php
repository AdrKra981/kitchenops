<?php

namespace Tests\Postgres;

use App\Auth\Scopes;
use Firebase\JWT\JWT;
use Illuminate\Http\Client\Request as OutgoingRequest;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Http;
use Illuminate\Support\Str;
use Illuminate\Testing\TestResponse;
use Tests\Concerns\IssuesAiServiceTokens;
use Tests\TestCase;

/**
 * Decision endpoint against Postgres as kitchenops_app (RLS), drafts inserted directly, AI service faked with Http::fake.
 * Each test runs in one rolled-back transaction. Concurrent decisions (FOR UPDATE) are not covered: one PHP process.
 */
class AgentRunDecisionEndpointTest extends TestCase
{
    use IssuesAiServiceTokens;

    private const TENANT_A = '00000000-0000-0000-0000-00000000000a';
    private const TENANT_B = '00000000-0000-0000-0000-00000000000b';
    private const USER_A = '00000000-0000-0000-0000-0000000000d1';
    private const USER_B = '00000000-0000-0000-0000-0000000000d2';
    private const RESTAURANT_A = '00000000-0000-0000-0000-00000000000c';

    private static ?string $userPrivateKey = null;
    private string $userPublicKeyPath;
    private bool $pgsqlReady = false;
    private bool $aiDown = false;
    private string $thread;
    private string $supplier;
    private string $secondSupplier;
    /** @var string[] */
    private array $orderIds;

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
        $details = openssl_pkey_get_details(openssl_pkey_get_private(self::$userPrivateKey));
        $this->userPublicKeyPath = tempnam(sys_get_temp_dir(), 'user_pub_');
        file_put_contents($this->userPublicKeyPath, $details['key']);
        config([
            'jwt.public_key_path' => $this->userPublicKeyPath,
            'jwt.issuer' => 'kitchenops-api',
            'jwt.api_audience' => 'kitchenops-api',
            'jwt.leeway' => 5,
            'services.ai.base_url' => 'http://ai.test',
        ]);

        // One stub for the whole test: a second Http::fake() would not override it, so tests flip $aiDown instead.
        Http::fake(function ($request) {
            if ($this->aiDown) {
                // A rejected promise, as Guzzle reports a refused connection; throwing inside the stub is not equivalent.
                return Http::failedConnection('AI service down')($request);
            }

            return Http::response(['status' => 'approved'], 200);
        });
        $this->seedRunForTenantA();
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

    private function actAsTenant(string $tenantId): void
    {
        DB::select("SELECT set_config('app.tenant_id', ?, true)", [$tenantId]);
    }

    private function seedRunForTenantA(): void
    {
        $this->actAsTenant(self::TENANT_A);
        $suffix = Str::random(8);
        $this->thread = (string) Str::uuid();
        $this->supplier = $this->insertSupplier("Decision Fish {$suffix}");
        $this->secondSupplier = $this->insertSupplier("Decision Veg {$suffix}");
        $this->orderIds = [
            $this->insertOrder($this->supplier),
            $this->insertOrder($this->secondSupplier),
        ];
    }

    private function insertSupplier(string $name): string
    {
        $id = (string) Str::uuid();
        DB::table('suppliers')->insert(['id' => $id, 'name' => $name, 'country_code' => 'IE']);

        return $id;
    }

    private function insertOrder(string $supplierId, array $overrides = []): string
    {
        $id = (string) Str::uuid();
        DB::table('purchase_orders')->insert(array_merge([
            'id' => $id,
            'restaurant_id' => self::RESTAURANT_A,
            'supplier_id' => $supplierId,
            'currency' => 'EUR',
            'agent_thread_id' => $this->thread,
        ], $overrides));

        return $id;
    }

    private function userToken(string $tenantId, string $userId, array $scopes = Scopes::ALL): string
    {
        $now = time();

        return JWT::encode([
            'iss' => 'kitchenops-api',
            'aud' => ['kitchenops-api', 'kitchenops-ai'],
            'sub' => $userId,
            'tenant_id' => $tenantId,
            'scope' => implode(' ', $scopes),
            'iat' => $now,
            'nbf' => $now,
            'exp' => $now + 900,
        ], self::$userPrivateKey, 'RS256');
    }

    private function decide(mixed $approved, ?string $thread = null, string $tenantId = self::TENANT_A, string $userId = self::USER_A): TestResponse
    {
        $token = $this->userToken($tenantId, $userId);

        return $this->postJson('/api/agent-runs/' . ($thread ?? $this->thread) . '/decision', ['approved' => $approved],
            ['Authorization' => "Bearer {$token}"]);
    }

    private function orders(): array
    {
        $this->actAsTenant(self::TENANT_A);

        return DB::table('purchase_orders')->where('agent_thread_id', $this->thread)->orderBy('id')
            ->get(['id', 'status', 'decided_by', 'decided_at'])->all();
    }

    private function statuses(): array
    {
        return array_values(array_unique(array_map(fn ($order) => $order->status, $this->orders())));
    }

    public function test_approval_updates_every_draft_of_the_run_and_closes_the_agent_run(): void
    {
        $token = $this->userToken(self::TENANT_A, self::USER_A);

        $response = $this->postJson("/api/agent-runs/{$this->thread}/decision", ['approved' => true],
            ['Authorization' => "Bearer {$token}"]);

        $response->assertOk()->assertJson(['thread_id' => $this->thread, 'status' => 'approved', 'agent_synced' => true]);
        $this->assertEqualsCanonicalizing($this->orderIds, $response->json('order_ids'));
        foreach ($this->orders() as $order) {
            $this->assertSame('approved', $order->status);
            $this->assertSame(self::USER_A, $order->decided_by);
            $this->assertNotNull($order->decided_at);
        }
        Http::assertSent(fn (OutgoingRequest $request) => $request->url() === "http://ai.test/agent/order-runs/{$this->thread}/decision"
            && $request->data() === ['approved' => true]
            && $request->hasHeader('Authorization', "Bearer {$token}"));
    }

    public function test_rejection_marks_drafts_rejected(): void
    {
        $this->decide(false)->assertOk()->assertJson(['status' => 'rejected']);

        $this->assertSame(['rejected'], $this->statuses());
    }

    public function test_repeating_the_same_decision_changes_nothing_but_closes_the_agent_run_again(): void
    {
        $this->decide(true)->assertOk();
        $decidedAt = array_map(fn ($order) => $order->decided_at, $this->orders());

        $this->decide(true)->assertOk()->assertJson(['status' => 'approved', 'agent_synced' => true]);

        $this->assertSame($decidedAt, array_map(fn ($order) => $order->decided_at, $this->orders()));
        Http::assertSentCount(2);
    }

    public function test_opposite_decision_after_a_decision_is_a_conflict_and_skips_the_agent(): void
    {
        $this->decide(true)->assertOk();

        $this->decide(false)->assertStatus(409);

        $this->assertSame(['approved'], $this->statuses());
        Http::assertSentCount(1);
    }

    public function test_sent_order_in_the_run_blocks_a_decision(): void
    {
        $this->actAsTenant(self::TENANT_A);
        DB::table('purchase_orders')->where('id', $this->orderIds[0])->update([
            'status' => 'sent', 'decided_by' => self::USER_A, 'decided_at' => now(), 'sent_at' => now(),
        ]);

        $this->decide(true)->assertStatus(409);
        Http::assertNothingSent();
    }

    public function test_archived_supplier_blocks_approval_but_not_rejection(): void
    {
        $this->actAsTenant(self::TENANT_A);
        DB::table('suppliers')->where('id', $this->secondSupplier)->update(['archived_at' => now()]);

        $this->decide(true)->assertUnprocessable()->assertJson(['supplier_ids' => [$this->secondSupplier]]);
        $this->assertSame(['pending_approval'], $this->statuses());
        Http::assertNothingSent();

        $this->decide(false)->assertOk();
        $this->assertSame(['rejected'], $this->statuses());
    }

    public function test_another_tenant_gets_404_and_changes_nothing(): void
    {
        $this->decide(true, tenantId: self::TENANT_B, userId: self::USER_B)->assertNotFound();

        $this->assertSame(['pending_approval'], $this->statuses());
        Http::assertNothingSent();
    }

    public function test_unknown_or_malformed_thread_is_404(): void
    {
        $this->decide(true, thread: (string) Str::uuid())->assertNotFound();
        $this->decide(true, thread: 'not-a-uuid')->assertNotFound();
        Http::assertNothingSent();
    }

    public function test_decision_stays_committed_when_the_agent_is_unreachable(): void
    {
        $this->aiDown = true;

        $this->decide(true)->assertOk()->assertJson(['status' => 'approved', 'agent_synced' => false]);

        $this->assertSame(['approved'], $this->statuses());
    }

    public function test_approved_must_be_a_real_boolean(): void
    {
        foreach (['true', 1, '1', null] as $value) {
            $this->decide($value)->assertUnprocessable();
        }
        $this->assertSame(['pending_approval'], $this->statuses());
    }

    public function test_requires_a_user_token(): void
    {
        $this->postJson("/api/agent-runs/{$this->thread}/decision", ['approved' => true])->assertUnauthorized();
    }

    public function test_personal_access_token_jwt_cannot_approve(): void
    {
        $token = $this->userToken(self::TENANT_A, self::USER_A, Scopes::PERSONAL_TOKEN);

        $this->postJson("/api/agent-runs/{$this->thread}/decision", ['approved' => true], ['Authorization' => "Bearer {$token}"])
            ->assertForbidden()
            ->assertHeader('WWW-Authenticate', 'Bearer error="insufficient_scope", scope="orders:approve"');

        $this->assertSame(['pending_approval'], $this->statuses());
        Http::assertNothingSent();
    }
}
