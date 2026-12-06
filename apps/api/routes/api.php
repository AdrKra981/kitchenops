<?php

use App\Http\Controllers\AuthController;
use App\Http\Controllers\AgentPurchaseOrderController;
use App\Http\Controllers\AgentRunDecisionController;
use Illuminate\Support\Facades\Route;


Route::post('/login', [AuthController::class, 'login'])->middleware('throttle:5,1');
Route::post('/agent/purchase-orders', [AgentPurchaseOrderController::class, 'store'])->middleware('ai.service');
Route::post('/agent-runs/{threadId}/decision', AgentRunDecisionController::class)->middleware('auth.user');
