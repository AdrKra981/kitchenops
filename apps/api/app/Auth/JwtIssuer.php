<?php

namespace App\Auth;

use Firebase\JWT\JWT;
use Illuminate\Support\Str;
use InvalidArgumentException;

class JwtIssuer
{
    public function ttl(): int
    {
        $ttl = (int) config('jwt.ttl');
        if ($ttl <= 0) {
            throw new \RuntimeException('JWT_TTL must be positive');
        }

        return $ttl;
    }

    public function issue(string $userId, string $tenantId, array $scopes, array $extraClaims = []): string
    {
        if (!Str::isUuid($userId) || !Str::isUuid($tenantId)) {
            throw new InvalidArgumentException('User ID and tenant ID must be UUIDs.');
        }
        if ($scopes === []) {
            throw new InvalidArgumentException('At least one JWT scope is required.');
        }
        foreach ($scopes as $scope) {
            if (!in_array($scope, Scopes::ALL, true)) {
                throw new InvalidArgumentException('Each JWT scope must be a member of Scopes::ALL.');
            }
        }

        $audiences = config('jwt.audiences');
        if (!is_array($audiences) || !in_array(config('jwt.api_audience'), $audiences, true)) {
            throw new \RuntimeException('JWT_AUDIENCES must include JWT_API_AUDIENCE.');
        }
        $now = time();

        $payload = [
            'iss'       => config('jwt.issuer'),
            'aud'       => $audiences,
            'sub'       => (string) $userId,
            'tenant_id' => (string) $tenantId,
            'iat'       => $now,
            'nbf'       => $now,
            'exp'       => $now + $this->ttl(),
            'scope'     => implode(' ', $scopes),
        ];

        $collisions = array_intersect_key($extraClaims, $payload);
        if ($collisions !== []) {
            throw new InvalidArgumentException('Reserved JWT claims: ' . implode(', ', array_keys($collisions)));
        }

        $keyPath = config('jwt.private_key_path');
        if (!is_readable($keyPath)) {
            throw new \RuntimeException('JWT private key not found or not readable.');
        }
        $privateKey = file_get_contents($keyPath);

        return JWT::encode($payload + $extraClaims, $privateKey, 'RS256');
    }
}
