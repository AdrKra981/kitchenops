<?php

namespace App\Http\Controllers;

use Illuminate\Http\Client\ConnectionException;
use Illuminate\Http\JsonResponse;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Http;
use Illuminate\Support\Facades\Log;
use Illuminate\Support\Str;

class AgentRunDecisionController extends Controller
{
    public function __invoke(Request $request, string $threadId): JsonResponse
    {
        if (!Str::isUuid($threadId)) {
            return response()->json(['message' => 'Order run not found.'], 404);
        }

        $threadId = strtolower($threadId);
        $approved = $request->validate(['approved' => ['required', 'boolean:strict']])['approved'];
        $target = $approved ? 'approved' : 'rejected';
        $tenantId = $request->attributes->get('tenant_id');
        $userId = $request->attributes->get('user_id');

        $orderIds = DB::transaction(function () use ($threadId, $tenantId, $userId, $target): array|JsonResponse {
            DB::select("SELECT set_config('app.tenant_id', ?, true)", [$tenantId]);
            $orders = DB::table('purchase_orders')->where('agent_thread_id', $threadId);
            $drafts = (clone $orders)->orderBy('id')->lockForUpdate()->get(['id', 'status', 'supplier_id']);

            if ($drafts->isEmpty()) {
                return response()->json(['message' => 'Order run not found.'], 404);
            }
            if ($drafts->every(fn ($draft) => $draft->status === $target)) {
                return $drafts->pluck('id')->all();
            }
            if ($drafts->contains(fn ($draft) => !in_array($draft->status, ['pending_approval', $target], true))) {
                return response()->json(['message' => 'An order already has an incompatible status.'], 409);
            }

            if ($target === 'approved') {
                // Keep suppliers from being archived between the check and commit.
                $suppliers = DB::table('suppliers')->whereIn('id', $drafts->pluck('supplier_id'))
                    ->orderBy('id')->sharedLock()->get(['id', 'archived_at']);
                $archived = $suppliers->whereNotNull('archived_at')->pluck('id');
                if ($archived->isNotEmpty()) {
                    return response()->json(['message' => 'Archived suppliers.', 'supplier_ids' => $archived], 422);
                }
            }

            $now = now();
            $orders->where('status', 'pending_approval')->update([
                'status' => $target,
                'decided_by' => $userId,
                'decided_at' => $now,
                'updated_at' => $now,
            ]);

            return $drafts->pluck('id')->all();
        });

        if ($orderIds instanceof JsonResponse) {
            return $orderIds;
        }

        return response()->json([
            'thread_id' => $threadId,
            'status' => $target,
            'order_ids' => $orderIds,
            'agent_synced' => $this->syncDecision($threadId, $approved, $request->bearerToken()),
        ]);
    }

    private function syncDecision(string $threadId, bool $approved, string $token): bool
    {
        try {
            $response = Http::baseUrl(config('services.ai.base_url'))->withToken($token)
                ->acceptJson()->withoutRedirecting()->connectTimeout(3)->timeout(config('services.ai.timeout'))
                ->post("/agent/order-runs/{$threadId}/decision", ['approved' => $approved]);
        } catch (ConnectionException) {
            Log::warning('Could not reach AI service to sync decision.', ['thread_id' => $threadId]);
            return false;
        }
        $code = $response->json('detail.code');
        if ($response->ok()) {
            return true;
        }
        $result = $response->json('detail.result');
        if ($response->status() === 409 && $code === 'run_finished' && $result === ($approved ? 'approved' : 'rejected')) {
            return true;
        }

        Log::log($response->serverError() ? 'warning' : 'error', 'AI service did not confirm decision sync.', [
            'thread_id' => $threadId,
            'http_status' => $response->status(),
            'code' => $code,
            'ai_result' => $result,
        ]);
        return false;
    }
}
