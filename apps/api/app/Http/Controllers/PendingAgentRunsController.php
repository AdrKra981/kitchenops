<?php

namespace App\Http\Controllers;

use App\Support\Timestamp;
use Illuminate\Http\JsonResponse;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\DB;

class PendingAgentRunsController extends Controller
{
    public function __invoke(Request $request): JsonResponse
    {
        $tenantId = $request->attributes->get('tenant_id');

        $runs = DB::transaction(function () use ($tenantId): array {
            DB::statement('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ');
            DB::select("SELECT set_config('app.tenant_id', ?, true)", [$tenantId]);

            $runs = DB::table('purchase_orders')
                ->where('status', 'pending_approval')
                ->whereNotNull('agent_thread_id')
                ->selectRaw('agent_thread_id as thread_id, min(created_at) as created_at')
                ->groupBy('agent_thread_id')
                ->orderBy('created_at')
                ->orderBy('agent_thread_id')
                ->limit(50)
                ->get();

            if ($runs->isEmpty()) {
                return [];
            }

            $threadIds = $runs->pluck('thread_id');
            $orders = DB::table('purchase_orders')
                ->whereIn('purchase_orders.agent_thread_id', $threadIds)
                ->join('suppliers', 'suppliers.id', '=', 'purchase_orders.supplier_id')
                ->select([
                    'purchase_orders.id',
                    'purchase_orders.agent_thread_id as thread_id',
                    'purchase_orders.supplier_id',
                    'suppliers.name as supplier_name',
                    'purchase_orders.status',
                    'purchase_orders.currency',
                    'purchase_orders.created_at',
                ])
                ->selectSub(fn ($q) => $q->from('purchase_order_lines')
                    ->selectRaw('sum(quantity * unit_price)')
                    ->whereColumn('purchase_order_lines.purchase_order_id', 'purchase_orders.id'), 'total')
                ->orderBy('purchase_orders.created_at')
                ->orderBy('purchase_orders.id')
                ->get();

            $orderIds = $orders->pluck('id');
            $linesByOrder = DB::table('purchase_order_lines')
                ->whereIn('purchase_order_lines.purchase_order_id', $orderIds)
                ->join('products', 'products.id', '=', 'purchase_order_lines.product_id')
                ->orderBy('products.name')
                ->orderBy('purchase_order_lines.product_id')
                ->get([
                    'purchase_order_lines.purchase_order_id',
                    'purchase_order_lines.product_id',
                    'products.name',
                    'products.unit',
                    'purchase_order_lines.quantity',
                    'purchase_order_lines.unit_price',
                ])
                ->groupBy('purchase_order_id');

            foreach ($orders as $order) {
                $order->created_at = Timestamp::toUtcIso8601($order->created_at);
                $order->lines = $linesByOrder->get($order->id, []);
            }

            $ordersByThread = $orders->groupBy('thread_id');
            foreach ($runs as $run) {
                $run->created_at = Timestamp::toUtcIso8601($run->created_at);
                $runOrders = $ordersByThread->get($run->thread_id, collect());
                $run->orders = $runOrders;
                $run->has_decided_orders = $runOrders->contains(fn ($order) => $order->status !== 'pending_approval');
            }

            return $runs->all();
        });

        return response()->json($runs);
    }
}
