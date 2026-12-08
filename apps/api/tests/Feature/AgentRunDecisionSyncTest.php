<?php

namespace Tests\Feature;

use App\Http\Controllers\AgentRunDecisionController;
use Illuminate\Http\Client\ConnectionException;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Http;
use Illuminate\Support\Facades\Log;
use Illuminate\Support\Str;
use Monolog\Handler\TestHandler;
use PHPUnit\Framework\Attributes\DataProvider;
use Tests\TestCase;

class AgentRunDecisionSyncTest extends TestCase
{
    public static function responses(): array
    {
        return [
            [200, null, true, null],
            [409, 'run_finished', true, null, 'rejected'],
            [409, 'run_finished', false, 'error', 'approved'],
            [409, 'not_awaiting_approval', false, 'error'],
            [409, null, false, 'error'],
            [404, null, false, 'error'],
            [302, null, false, 'error'],
            [503, null, false, 'warning'],
            [null, null, false, 'warning'],
        ];
    }

    #[DataProvider('responses')]
    public function test_returns_committed_decision_after_sync_attempt(
        ?int $status, ?string $code, bool $synced, ?string $level, ?string $result = null
    ): void {
        $threadId = (string) Str::uuid();
        $ids = [(string) Str::uuid(), (string) Str::uuid()];
        $request = Request::create('/', 'POST', ['approved' => false]);
        $request->attributes->add(['tenant_id' => (string) Str::uuid(), 'user_id' => (string) Str::uuid()]);
        $request->headers->set('Authorization', 'Bearer test-token');
        DB::shouldReceive('transaction')->once()->andReturn($ids);
        $logs = new TestHandler();
        Log::channel()->getLogger()->pushHandler($logs);
        Http::fake(function ($outgoing) use ($threadId, $status, $code, $result) {
            $this->assertStringEndsWith("/agent/order-runs/{$threadId}/decision", $outgoing->url());
            $this->assertTrue($outgoing->hasHeader('Authorization', 'Bearer test-token'));
            $this->assertSame(['approved' => false], $outgoing->data());
            if ($status === null) {
                throw new ConnectionException('Connection failed');
            }
            $detail = ['code' => $code];
            if ($result !== null) {
                $detail['result'] = $result;
            }
            return Http::response(['detail' => $detail], $status);
        });

        $response = (new AgentRunDecisionController)($request, $threadId);
        $this->assertSame(200, $response->getStatusCode());
        $this->assertSame([
            'thread_id' => $threadId, 'status' => 'rejected', 'order_ids' => $ids, 'agent_synced' => $synced,
        ], $response->getData(true));
        if ($level === null) {
            $this->assertEmpty($logs->getRecords());
        } else {
            $this->assertTrue($logs->hasRecords($level));
        }
    }
}
