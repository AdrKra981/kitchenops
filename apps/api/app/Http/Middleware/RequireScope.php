<?php

namespace App\Http\Middleware;

use Closure;
use Illuminate\Http\Request;
use Symfony\Component\HttpFoundation\Response;

class RequireScope
{
    public function handle(Request $request, Closure $next, string $scope): Response
    {
        if (!in_array($scope, $request->attributes->get('scopes', []), true)) {
            return response()->json(['message' => 'Insufficient scope'], 403, [
                'WWW-Authenticate' => 'Bearer error="insufficient_scope", scope="' . $scope . '"',
            ]);
        }

        return $next($request);
    }
}
