<?php

use App\Http\Controllers\AuthController;
use App\Http\Controllers\AgentPurchaseOrderController;
use Illuminate\Support\Facades\Route;


Route::post('/login', [AuthController::class, 'login'])->middleware('throttle:5,1');
Route::post('/agent/purchase-orders', [AgentPurchaseOrderController::class, 'store'])->middleware('ai.service');
