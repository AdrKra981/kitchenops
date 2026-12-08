<?php

use App\Http\Controllers\AuthController;
use App\Http\Controllers\ApiTokenController;
use App\Http\Controllers\AgentPurchaseOrderController;
use App\Http\Controllers\AgentRunDecisionController;
use Illuminate\Support\Facades\Route;


Route::post('/login', [AuthController::class, 'login'])->middleware('throttle:5,1,login');
Route::post('/tokens/exchange', [ApiTokenController::class, 'exchange'])->middleware('throttle:30,1,pat-exchange');
Route::post('/agent/purchase-orders', [AgentPurchaseOrderController::class, 'store'])->middleware('ai.service');
Route::post('/agent-runs/{threadId}/decision', AgentRunDecisionController::class)->middleware('auth.user');
