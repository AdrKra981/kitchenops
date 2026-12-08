<?php

namespace App\Http\Middleware;

use Closure;
use Firebase\JWT\JWT;
use Firebase\JWT\Key;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\Log;
use Illuminate\Support\Str;
use Symfony\Component\HttpFoundation\Response;

class VerifyUserToken
{
    public function handle(Request $request, Closure $next): Response
    {
        $token = $request->bearerToken();
        if ($token === null || $token === '') {
            return $this->unauthorized('Missing bearer token');
        }

        $path = config('jwt.public_key_path');
        if (!is_file($path) || !is_readable($path)) {
            throw new \RuntimeException('User JWT public key not found or not readable.');
        }
        $pem = file_get_contents($path);
        $publicKey = $pem === false ? false : openssl_pkey_get_public($pem);
        if ($publicKey === false) {
            throw new \RuntimeException('Cannot load user JWT public key.');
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
        if (($claims->iss ?? null) !== config('jwt.issuer')) {
            return $this->unauthorized('Invalid issuer');
        }
        $audiences = $claims->aud ?? null;
        if (is_string($audiences)) {
            $audiences = [$audiences];
        }
        if (!is_array($audiences) || array_filter($audiences, 'is_string') !== $audiences
            || !in_array(config('jwt.api_audience'), $audiences, true)) {
            return $this->unauthorized('Invalid audience');
        }
        if (!Str::isUuid($claims->tenant_id ?? null)) {
            return $this->unauthorized('Invalid tenant_id');
        }
        if (!is_string($claims->sub ?? null) || trim($claims->sub) === '') {
            return $this->unauthorized('Invalid sub');
        }

        $request->attributes->set('tenant_id', $claims->tenant_id);
        $request->attributes->set('user_id', $claims->sub);
        $scopes = is_string($claims->scope ?? null)
            ? array_values(array_filter(explode(' ', $claims->scope)))
            : [];
        $request->attributes->set('scopes', $scopes);

        return $next($request);
    }

    private function unauthorized(string $reason): Response
    {
        Log::warning('User token validation failed', ['reason' => $reason]);

        return response()->json(['message' => 'Invalid authentication credentials'], 401, [
            'WWW-Authenticate' => 'Bearer',
        ]);
    }
}
