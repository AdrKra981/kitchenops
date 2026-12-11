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
 * GET /api/agent-runs/pending against Postgres as kitchenops_app (RLS). Each test runs in one rolled-back transaction.
 * The outer transaction is REPEATABLE READ from its first statement: the controller sets the same level inside a savepoint,
 * which Postgres accepts only when the level does not change.
 * now() is fixed for the whole transaction, so ordering tests set created_at explicitly (far in the past, before any other data).
 */
class PendingAgentRunsTest extends TestCase
{
    use IssuesAiServiceTokens;

    private const TENANT_A = '00000000-0000-0000-0000-00000000000a';
    private const TENANT_B = '00000000-0000-0000-0000-00000000000b';
    private const USER_A = '00000000-0000-0000-0000-0000000000d1';
    private const USER_B = '00000000-0000-0000-0000-0000000000d2';
    private const RESTAURANT_A = '00000000-0000-0000-0000-00000000000c';
    private const RESTAURANT_B = '00000000-0000-0000-0000-00000000000e';

    private static ?string $userPrivateKey = null;
    private string $userPublicKeyPath;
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
        DB::statement('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ');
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
        ]);

        $this->actAsTenant(self::TENANT_A);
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

    private function insertSupplier(string $name): string
    {
        $id = (string) Str::uuid();
        DB::table('suppliers')->insert(['id' => $id, 'name' => $name . ' ' . Str::random(6), 'country_code' => 'IE']);

        return $id;
    }

    private function insertProduct(string $name): string
    {
        $id = (string) Str::uuid();
        DB::table('products')->insert(['id' => $id, 'name' => $name . ' ' . Str::random(6), 'unit' => 'kg']);

        return $id;
    }

    private function insertOrder(?string $thread, string $supplierId, array $overrides = []): string
    {
        $id = (string) Str::uuid();
        $decided = in_array($overrides['status'] ?? 'pending_approval', ['approved', 'rejected'], true);
        DB::table('purchase_orders')->insert(array_merge([
            'id' => $id,
            'restaurant_id' => self::RESTAURANT_A,
            'supplier_id' => $supplierId,
            'currency' => 'EUR',
            'agent_thread_id' => $thread,
            'created_at' => '2000-01-01 00:00:00+00',
        ], $decided ? ['decided_by' => self::USER_A, 'decided_at' => DB::raw('now()')] : [], $overrides));

        return $id;
    }

    private function insertLine(string $orderId, string $productId, string $quantity, string $unitPrice): void
    {
        DB::table('purchase_order_lines')->insert([
            'purchase_order_id' => $orderId,
            'product_id' => $productId,
            'quantity' => $quantity,
            'unit_price' => $unitPrice,
        ]);
    }

    private function userToken(string $tenantId, string $userId, array $scopes): string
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

    private function pending(string $tenantId = self::TENANT_A, string $userId = self::USER_A, array $scopes = Scopes::ALL): TestResponse
    {
        return $this->getJson('/api/agent-runs/pending', ['Authorization' => 'Bearer ' . $this->userToken($tenantId, $userId, $scopes)]);
    }

    /** @return string[] thread ids in response order */
    private function threads(TestResponse $response): array
    {
        return array_column($response->json(), 'thread_id');
    }

    private function findRun(TestResponse $response, string $thread): ?array
    {
        foreach ($response->json() as $run) {
            if ($run['thread_id'] === $thread) {
                return $run;
            }
        }

        return null;
    }

    public function test_pending_run_is_listed_with_orders_lines_and_exact_totals(): void
    {
        $thread = (string) Str::uuid();
        $fish = $this->insertSupplier('Pending Fish');
        $veg = $this->insertSupplier('Pending Veg');
        $salmon = $this->insertProduct('A salmon');
        $cod = $this->insertProduct('B cod');
        $leek = $this->insertProduct('C leek');
        $fishOrder = $this->insertOrder($thread, $fish);
        $vegOrder = $this->insertOrder($thread, $veg, ['created_at' => '2000-01-01 00:00:01+00']);
        $this->insertLine($fishOrder, $cod, '2.500', '10.1000');
        $this->insertLine($fishOrder, $salmon, '12', '3.45');
        $this->insertLine($vegOrder, $leek, '0.333', '0.3333');

        $response = $this->pending()->assertOk();
        $run = $this->findRun($response, $thread);

        $this->assertNotNull($run);
        $this->assertFalse($run['has_decided_orders']);
        $this->assertSame('2000-01-01T00:00:00Z', $run['created_at']);
        $this->assertTrue(array_is_list($run['orders']));
        $this->assertSame(['2000-01-01T00:00:00Z', '2000-01-01T00:00:01Z'], array_column($run['orders'], 'created_at'));
        $this->assertSame([$fishOrder, $vegOrder], array_column($run['orders'], 'id'));

        [$first, $second] = $run['orders'];
        $this->assertSame('pending_approval', $first['status']);
        $this->assertSame('EUR', $first['currency']);
        // numeric(10,3) * numeric(12,4) has scale 7; a float would print 66.65 and could lose digits.
        $this->assertSame('66.6500000', $first['total']);
        $this->assertSame('0.1109889', $second['total']);

        $this->assertTrue(array_is_list($first['lines']));
        $this->assertSame([$salmon, $cod], array_column($first['lines'], 'product_id'));
        $this->assertSame('12.000', $first['lines'][0]['quantity']);
        $this->assertSame('3.4500', $first['lines'][0]['unit_price']);
        $this->assertSame('kg', $first['lines'][0]['unit']);
    }

    public function test_partly_decided_run_is_listed_with_every_order_and_the_flag(): void
    {
        $thread = (string) Str::uuid();
        $approved = $this->insertOrder($thread, $this->insertSupplier('Mixed Fish'), ['status' => 'approved']);
        $pending = $this->insertOrder($thread, $this->insertSupplier('Mixed Veg'), ['created_at' => '2000-01-01 00:00:01+00']);

        $run = $this->findRun($this->pending()->assertOk(), $thread);

        $this->assertNotNull($run);
        $this->assertTrue($run['has_decided_orders']);
        $this->assertSame([$approved, $pending], array_column($run['orders'], 'id'));
        $this->assertSame(['approved', 'pending_approval'], array_column($run['orders'], 'status'));
    }

    public function test_fully_decided_run_is_not_listed(): void
    {
        $thread = (string) Str::uuid();
        $this->insertOrder($thread, $this->insertSupplier('Done Fish'), ['status' => 'approved']);
        $this->insertOrder($thread, $this->insertSupplier('Done Veg'), ['status' => 'approved']);

        $this->assertNotContains($thread, $this->threads($this->pending()->assertOk()));
    }

    public function test_order_without_thread_is_not_listed_as_a_run(): void
    {
        $this->insertOrder(null, $this->insertSupplier('Manual'));

        $this->assertNotContains(null, $this->threads($this->pending()->assertOk()));
    }

    public function test_runs_are_ordered_by_their_oldest_pending_order(): void
    {
        $older = (string) Str::uuid();
        $newer = (string) Str::uuid();
        $this->insertOrder($newer, $this->insertSupplier('Newer'), ['created_at' => '1990-01-02 00:00:00+00']);
        $this->insertOrder($older, $this->insertSupplier('Older'), ['created_at' => '1990-01-01 00:00:00+00']);

        $threads = $this->threads($this->pending()->assertOk());

        $this->assertSame([$older, $newer], array_slice($threads, 0, 2));
    }

    public function test_at_most_fifty_runs_are_returned_oldest_first(): void
    {
        $supplier = $this->insertSupplier('Bulk');
        $threads = [];
        for ($i = 0; $i < 51; $i++) {
            $threads[] = $thread = (string) Str::uuid();
            $this->insertOrder($thread, $supplier, ['created_at' => sprintf('1980-01-01 00:00:%02d+00', $i)]);
        }

        $listed = $this->threads($this->pending()->assertOk());

        $this->assertCount(50, $listed);
        $this->assertSame(array_slice($threads, 0, 50), $listed);
        $this->assertNotContains($threads[50], $listed);
    }

    public function test_runs_of_another_tenant_are_not_visible(): void
    {
        $threadA = (string) Str::uuid();
        $this->insertOrder($threadA, $this->insertSupplier('Tenant A'));

        $this->actAsTenant(self::TENANT_B);
        $threadB = (string) Str::uuid();
        $this->insertOrder($threadB, $this->insertSupplier('Tenant B'), ['restaurant_id' => self::RESTAURANT_B]);
        // Leave tenant A set on the outer transaction: a controller that forgot set_config would then leak A to B.
        $this->actAsTenant(self::TENANT_A);

        $asB = $this->threads($this->pending(self::TENANT_B, self::USER_B)->assertOk());
        $this->assertContains($threadB, $asB);
        $this->assertNotContains($threadA, $asB);

        $asA = $this->threads($this->pending()->assertOk());
        $this->assertContains($threadA, $asA);
        $this->assertNotContains($threadB, $asA);
    }

    public function test_token_without_orders_approve_scope_is_forbidden(): void
    {
        $this->pending(scopes: Scopes::PERSONAL_TOKEN)
            ->assertForbidden()
            ->assertHeader('WWW-Authenticate', 'Bearer error="insufficient_scope", scope="orders:approve"');
    }

    public function test_request_without_token_is_unauthorized(): void
    {
        $this->getJson('/api/agent-runs/pending')->assertUnauthorized();
    }
}
