<?php

use App\Http\Controllers\AuthController;
use App\Http\Controllers\ApiTokenController;
use App\Http\Controllers\AgentPurchaseOrderController;
use App\Http\Controllers\AgentRunDecisionController;
use App\Http\Controllers\PendingAgentRunsController;
use Illuminate\Support\Facades\Route;


Route::post('/login', [AuthController::class, 'login'])->middleware('throttle:5,1,login');
Route::post('/tokens/exchange', [ApiTokenController::class, 'exchange'])->middleware('throttle:30,1,pat-exchange');
Route::middleware(['auth.user', 'scope:tokens:manage'])->group(function () {
    Route::post('/tokens', [ApiTokenController::class, 'store']);
    Route::get('/tokens', [ApiTokenController::class, 'index']);
    Route::delete('/tokens/{id}', [ApiTokenController::class, 'destroy']);
});
Route::post('/agent/purchase-orders', [AgentPurchaseOrderController::class, 'store'])->middleware('ai.service');
Route::post('/agent-runs/{threadId}/decision', AgentRunDecisionController::class)
    ->middleware(['auth.user', 'scope:orders:approve']);
Route::get('/agent-runs/pending', PendingAgentRunsController::class)
    ->middleware(['auth.user', 'scope:orders:approve']);
