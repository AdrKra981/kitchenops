<?php

namespace App\Http\Controllers;

use Closure;
use Illuminate\Database\UniqueConstraintViolationException;
use Illuminate\Http\JsonResponse;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Str;
use stdClass;

class AgentPurchaseOrderController extends Controller
{
    public function store(Request $request): JsonResponse
    {
        $validated = $request->validate([
            'restaurant_id' => ['required', 'uuid'],
            'supplier_id' => ['required', 'uuid'],
            'currency' => ['required', 'regex:/^[A-Z]{3}$/'],
            'lines' => ['required', 'array', 'min:1', 'max:100'],
            'lines.*.product_id' => ['required', 'uuid', 'distinct:ignore_case'],
            'lines.*.quantity' => ['required', 'numeric', 'gt:0', 'lt:10000000', 'decimal:0,3'],
        ]);

        $tenantId = $request->attributes->get('tenant_id');
        $threadId = $request->attributes->get('thread_id');

        try {
            return $this->inTenantTransaction($tenantId, function () use ($threadId, $validated) {
                $existing = $this->findExisting($threadId, $validated['supplier_id']);
                if ($existing !== null) {
                    return $this->existingResponse($existing, $validated);
                }

                return $this->createDraft($threadId, $validated);
            });
        } catch (UniqueConstraintViolationException $e) {
            return $this->inTenantTransaction($tenantId, function () use ($threadId, $validated, $e) {
                $existing = $this->findExisting($threadId, $validated['supplier_id']);
                if ($existing === null) {
                    throw $e;
                }

                return $this->existingResponse($existing, $validated);
            });
        }
    }

    private function inTenantTransaction(string $tenantId, Closure $work): JsonResponse
    {
        return DB::transaction(function () use ($tenantId, $work) {
            DB::select("SELECT set_config('app.tenant_id', ?, true)", [$tenantId]);

            return $work();
        });
    }

    private function findExisting(string $threadId, string $supplierId): ?stdClass
    {
        $order = DB::table('purchase_orders')
            ->where('agent_thread_id', $threadId)
            ->where('supplier_id', $supplierId)
            ->first(['id', 'restaurant_id', 'currency', 'status']);

        if ($order !== null) {
            $order->lines = DB::table('purchase_order_lines')->where('purchase_order_id', $order->id)
                ->get(['product_id', 'quantity']);
        }

        return $order;
    }

    private function quantityMap(iterable $lines): array
    {
        $quantities = [];
        foreach ($lines as $line) {
            $productId = strtolower(data_get($line, 'product_id'));
            $quantities[$productId] = bcadd((string) data_get($line, 'quantity'), '0', 3);
        }
        ksort($quantities);

        return $quantities;
    }

    private function sameRequest(stdClass $existing, array $validated): bool
    {
        return $existing->restaurant_id === strtolower($validated['restaurant_id'])
            && $existing->currency === $validated['currency']
            && $this->quantityMap($existing->lines) === $this->quantityMap($validated['lines']);
    }

    private function existingResponse(stdClass $existing, array $validated): JsonResponse
    {
        if (!$this->sameRequest($existing, $validated)) {
            return response()->json([
                'id' => $existing->id,
                'message' => 'A different order already exists for this thread and supplier.',
            ], 409);
        }

        return response()->json(['id' => $existing->id, 'status' => $existing->status]);
    }

    private function createDraft(string $threadId, array $validated): JsonResponse
    {
        $restaurantId = $validated['restaurant_id'];
        $supplierId = $validated['supplier_id'];
        if (DB::table('restaurants')->where('id', $restaurantId)->sharedLock()->first(['id']) === null) {
            return response()->json(['message' => 'Restaurant not found.'], 422);
        }
        if (DB::table('suppliers')->where('id', $supplierId)->whereNull('archived_at')->sharedLock()->first(['id']) === null) {
            return response()->json(['message' => 'Supplier not found or archived.'], 422);
        }

        $quantities = $this->quantityMap($validated['lines']);
        $prices = DB::table('supplier_prices')
            ->where('supplier_id', $supplierId)
            ->where('currency', $validated['currency'])
            ->whereIn('product_id', array_keys($quantities))
            ->whereRaw('valid_from <= CURRENT_DATE AND (valid_to IS NULL OR CURRENT_DATE < valid_to)')
            ->pluck('price', 'product_id')->all();
        $missing = array_keys(array_diff_key($quantities, $prices));
        if ($missing !== []) {
            return response()->json(['message' => 'Missing supplier prices.', 'missing_product_ids' => $missing], 422);
        }

        $orderId = (string) Str::uuid();
        DB::table('purchase_orders')->insert([
            'id' => $orderId,
            'restaurant_id' => $restaurantId,
            'supplier_id' => $supplierId,
            'currency' => $validated['currency'],
            'agent_thread_id' => $threadId,
        ]);
        $lines = [];
        foreach ($quantities as $productId => $quantity) {
            $lines[] = [
                'purchase_order_id' => $orderId,
                'product_id' => $productId,
                'quantity' => $quantity,
                'unit_price' => $prices[$productId],
            ];
        }
        DB::table('purchase_order_lines')->insert($lines);

        return response()->json(['id' => $orderId, 'status' => 'pending_approval'], 201);
    }
}
