<?php

namespace Tests\Postgres;

use Illuminate\Support\Facades\DB;
use Illuminate\Support\Str;
use Illuminate\Testing\TestResponse;
use Tests\Concerns\IssuesAiServiceTokens;
use Tests\TestCase;

/**
 * Runs against a migrated Postgres with infra/checks/domain-fixtures.sql loaded, as kitchenops_app (RLS applies).
 * Every test runs inside one transaction that is rolled back, so the data created here never persists.
 * Locally the tests are skipped when Postgres is unreachable; CI sets REQUIRE_PGSQL_TESTS=1 to fail instead.
 */
class AgentPurchaseOrderEndpointTest extends TestCase
{
    use IssuesAiServiceTokens;

    private const TENANT_A = '00000000-0000-0000-0000-00000000000a';
    private const TENANT_B = '00000000-0000-0000-0000-00000000000b';
    private const RESTAURANT_A = '00000000-0000-0000-0000-00000000000c';
    private const RESTAURANT_B = '00000000-0000-0000-0000-00000000000e';
    private const URI = '/api/agent/purchase-orders';

    private string $thread;
    private string $supplier;
    private string $secondSupplier;
    private string $archivedSupplier;
    private string $pricedProduct;
    private string $expiredPriceProduct;
    private string $unpricedProduct;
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
        $this->setUpAiServiceKeys();
        $this->seedTenantA();
    }

    protected function tearDown(): void
    {
        if ($this->pgsqlReady) {
            while (DB::transactionLevel() > 0) {
                DB::rollBack();
            }
            $this->tearDownAiServiceKeys();
        }

        parent::tearDown();
    }

    private function actAsTenant(string $tenantId): void
    {
        DB::select("SELECT set_config('app.tenant_id', ?, true)", [$tenantId]);
    }

    private function seedTenantA(): void
    {
        $this->actAsTenant(self::TENANT_A);
        $suffix = Str::random(8);

        $this->thread = (string) Str::uuid();
        $this->supplier = $this->insertSupplier("Fish Co {$suffix}");
        $this->secondSupplier = $this->insertSupplier("Second Fish Co {$suffix}");
        $this->archivedSupplier = $this->insertSupplier("Gone Co {$suffix}", archived: true);

        $this->pricedProduct = $this->insertProduct("Cod {$suffix}");
        $this->expiredPriceProduct = $this->insertProduct("Hake {$suffix}");
        $this->unpricedProduct = $this->insertProduct("Turbot {$suffix}");

        $this->insertPrice($this->supplier, $this->pricedProduct, '2.0000', 'CURRENT_DATE - 30', 'CURRENT_DATE - 5');
        $this->insertPrice($this->supplier, $this->pricedProduct, '3.2500', 'CURRENT_DATE - 5', null);
        $this->insertPrice($this->supplier, $this->expiredPriceProduct, '4.0000', 'CURRENT_DATE - 30', 'CURRENT_DATE');
        $this->insertPrice($this->secondSupplier, $this->pricedProduct, '3.1000', 'CURRENT_DATE - 5', null);
        $this->insertPrice($this->archivedSupplier, $this->pricedProduct, '1.0000', 'CURRENT_DATE - 5', null);
    }

    private function insertSupplier(string $name, bool $archived = false): string
    {
        $id = (string) Str::uuid();
        DB::table('suppliers')->insert([
            'id' => $id,
            'name' => $name,
            'country_code' => 'IE',
            'archived_at' => $archived ? DB::raw('now()') : null,
        ]);

        return $id;
    }

    private function insertProduct(string $name): string
    {
        $id = (string) Str::uuid();
        DB::table('products')->insert(['id' => $id, 'name' => $name, 'unit' => 'kg']);

        return $id;
    }

    private function insertPrice(string $supplierId, string $productId, string $price, string $from, ?string $to): void
    {
        DB::table('supplier_prices')->insert([
            'supplier_id' => $supplierId,
            'product_id' => $productId,
            'currency' => 'EUR',
            'price' => $price,
            'valid_from' => DB::raw($from),
            'valid_to' => $to === null ? null : DB::raw($to),
        ]);
    }

    private function body(array $overrides = []): array
    {
        return array_merge([
            'restaurant_id' => self::RESTAURANT_A,
            'supplier_id' => $this->supplier,
            'currency' => 'EUR',
            'lines' => [['product_id' => $this->pricedProduct, 'quantity' => '12.5']],
        ], $overrides);
    }

    private function send(array $body, string $tenantId = self::TENANT_A, ?string $threadId = null): TestResponse
    {
        $token = $this->aiServiceToken($tenantId, $threadId ?? $this->thread);

        return $this->postJson(self::URI, $body, ['Authorization' => "Bearer {$token}"]);
    }

    private function ordersForThread(string $tenantId): int
    {
        $this->actAsTenant($tenantId);

        return DB::table('purchase_orders')->where('agent_thread_id', $this->thread)->count();
    }

    public function test_creates_draft_with_price_snapshot_from_current_price(): void
    {
        $response = $this->send($this->body())->assertCreated()->assertJson(['status' => 'pending_approval']);
        $orderId = $response->json('id');

        $this->actAsTenant(self::TENANT_A);
        $order = DB::table('purchase_orders')->where('id', $orderId)->first();
        $this->assertSame(self::TENANT_A, $order->tenant_id);
        $this->assertSame($this->thread, $order->agent_thread_id);
        $this->assertSame('pending_approval', $order->status);
        $this->assertSame('EUR', $order->currency);

        $lines = DB::table('purchase_order_lines')->where('purchase_order_id', $orderId)->get();
        $this->assertCount(1, $lines);
        $this->assertSame('12.500', $lines[0]->quantity);
        $this->assertSame('3.2500', $lines[0]->unit_price, 'snapshot must use the price valid today, not the expired one');
    }

    public function test_identical_retry_returns_existing_draft(): void
    {
        $firstId = $this->send($this->body())->assertCreated()->json('id');

        $retry = $this->body(['lines' => [['product_id' => strtoupper($this->pricedProduct), 'quantity' => '12.500']]]);
        $this->send($retry)->assertOk()->assertJson(['id' => $firstId]);

        $this->assertSame(1, $this->ordersForThread(self::TENANT_A));
    }

    public function test_retry_with_different_body_is_a_conflict_and_keeps_the_original(): void
    {
        $firstId = $this->send($this->body())->assertCreated()->json('id');

        $this->send($this->body(['lines' => [['product_id' => $this->pricedProduct, 'quantity' => '13']]]))
            ->assertStatus(409);

        $this->assertSame(1, $this->ordersForThread(self::TENANT_A));
        $this->assertSame('12.500', DB::table('purchase_order_lines')->where('purchase_order_id', $firstId)->value('quantity'));
    }

    public function test_same_thread_with_another_supplier_creates_a_separate_draft(): void
    {
        $this->send($this->body())->assertCreated();
        $this->send($this->body(['supplier_id' => $this->secondSupplier]))->assertCreated();

        $this->assertSame(2, $this->ordersForThread(self::TENANT_A));
    }

    public function test_product_without_price_is_rejected_and_nothing_is_saved(): void
    {
        $body = $this->body(['lines' => [
            ['product_id' => $this->pricedProduct, 'quantity' => '1'],
            ['product_id' => $this->unpricedProduct, 'quantity' => '1'],
        ]]);

        $this->send($body)->assertUnprocessable()->assertJson(['missing_product_ids' => [$this->unpricedProduct]]);

        $this->assertSame(0, $this->ordersForThread(self::TENANT_A));
    }

    public function test_price_that_expired_today_is_not_used(): void
    {
        $body = $this->body(['lines' => [['product_id' => $this->expiredPriceProduct, 'quantity' => '1']]]);

        $this->send($body)->assertUnprocessable()->assertJson(['missing_product_ids' => [$this->expiredPriceProduct]]);
    }

    public function test_currency_without_prices_is_rejected(): void
    {
        $this->send($this->body(['currency' => 'USD']))->assertUnprocessable();
    }

    public function test_archived_supplier_is_rejected(): void
    {
        $this->send($this->body(['supplier_id' => $this->archivedSupplier]))->assertUnprocessable();

        $this->assertSame(0, $this->ordersForThread(self::TENANT_A));
    }

    public function test_restaurant_of_another_tenant_is_rejected(): void
    {
        $this->send($this->body(['restaurant_id' => self::RESTAURANT_B]))->assertUnprocessable();
    }

    public function test_tenant_id_in_body_is_ignored(): void
    {
        $orderId = $this->send($this->body(['tenant_id' => self::TENANT_B]))->assertCreated()->json('id');

        $this->actAsTenant(self::TENANT_A);
        $this->assertSame(self::TENANT_A, DB::table('purchase_orders')->where('id', $orderId)->value('tenant_id'));
    }

    public function test_another_tenant_cannot_see_or_reuse_the_draft(): void
    {
        $this->send($this->body())->assertCreated();

        // Same thread and supplier ids, but tenant B: under RLS neither the draft nor the supplier exists for B.
        $this->send($this->body(['restaurant_id' => self::RESTAURANT_B]), self::TENANT_B)->assertUnprocessable();

        $this->assertSame(0, $this->ordersForThread(self::TENANT_B));
        $this->assertSame(1, $this->ordersForThread(self::TENANT_A));
    }

    public function test_shape_validation_rejects_bad_lines(): void
    {
        $upper = strtoupper($this->pricedProduct);
        $cases = [
            'duplicate product differing only in case' => [['product_id' => $this->pricedProduct, 'quantity' => '1'], ['product_id' => $upper, 'quantity' => '2']],
            'four decimal places' => [['product_id' => $this->pricedProduct, 'quantity' => '1.2345']],
            'above column capacity' => [['product_id' => $this->pricedProduct, 'quantity' => '100000000']],
            'zero quantity' => [['product_id' => $this->pricedProduct, 'quantity' => '0']],
            'no lines' => [],
        ];

        foreach ($cases as $label => $lines) {
            $this->send($this->body(['lines' => $lines]))->assertUnprocessable();
            $this->assertSame(0, $this->ordersForThread(self::TENANT_A), $label);
        }
    }
}
