<?php

namespace App\Http\Middleware;

use Closure;
use Firebase\JWT\JWT;
use Firebase\JWT\Key;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\Log;
use Illuminate\Support\Str;
use Symfony\Component\HttpFoundation\Response;

class VerifyAiServiceToken
{
    public function handle(Request $request, Closure $next): Response
    {
        $token = $request->bearerToken();
        if ($token === null || $token === '') {
            return $this->unauthorized('Missing bearer token');
        }

        $path = config('jwt.ai_public_key_path');
        if (!is_file($path) || !is_readable($path)) {
            throw new \RuntimeException('AI service public key not found or not readable.');
        }
        $pem = file_get_contents($path);
        $publicKey = $pem === false ? false : openssl_pkey_get_public($pem);
        if ($publicKey === false) {
            throw new \RuntimeException('Cannot load AI service public key.');
        }

        $previousLeeway = JWT::$leeway;
        try {
            JWT::$leeway = config('jwt.leeway');
            $claims = JWT::decode($token, new Key($publicKey, 'RS256'));
        } catch (\UnexpectedValueException | \DomainException $e) {
            return $this->unauthorized($e->getMessage());
        } finally {
            JWT::$leeway = $previousLeeway;
        }

        if (!isset($claims->exp)) {
            return $this->unauthorized('Missing exp');
        }
        if (($claims->iss ?? null) !== config('jwt.ai_issuer')) {
            return $this->unauthorized('Invalid issuer');
        }
        if (($claims->aud ?? null) !== config('jwt.ai_audience')) {
            return $this->unauthorized('Invalid audience');
        }
        if (!Str::isUuid($claims->tenant_id ?? null)) {
            return $this->unauthorized('Invalid tenant_id');
        }
        if (!is_string($claims->thread_id ?? null) || trim($claims->thread_id) === '') {
            return $this->unauthorized('Invalid thread_id');
        }

        $request->attributes->set('tenant_id', $claims->tenant_id);
        $request->attributes->set('thread_id', $claims->thread_id);

        return $next($request);
    }

    private function unauthorized(string $reason): Response
    {
        Log::warning('AI service token validation failed', ['reason' => $reason]);

        return response()->json(['message' => 'Invalid authentication credentials'], 401, [
            'WWW-Authenticate' => 'Bearer',
        ]);
    }
}
