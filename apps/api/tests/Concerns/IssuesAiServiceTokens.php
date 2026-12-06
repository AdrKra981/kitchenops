<?php

namespace Tests\Concerns;

use Firebase\JWT\JWT;

/**
 * Throwaway RSA key pair for signing AI service tokens in tests.
 * Call setUpAiServiceKeys() in setUp() and tearDownAiServiceKeys() in tearDown().
 */
trait IssuesAiServiceTokens
{
    private static ?string $aiServicePrivateKey = null;
    private string $aiServicePublicKeyPath;

    protected function setUpAiServiceKeys(): void
    {
        self::$aiServicePrivateKey ??= self::generatePrivateKey();

        $details = openssl_pkey_get_details(openssl_pkey_get_private(self::$aiServicePrivateKey));
        $this->aiServicePublicKeyPath = tempnam(sys_get_temp_dir(), 'ai_pub_');
        file_put_contents($this->aiServicePublicKeyPath, $details['key']);

        config([
            'jwt.ai_public_key_path' => $this->aiServicePublicKeyPath,
            'jwt.ai_issuer' => 'kitchenops-ai',
            'jwt.ai_audience' => 'kitchenops-api',
            'jwt.leeway' => 5,
        ]);
    }

    protected function tearDownAiServiceKeys(): void
    {
        @unlink($this->aiServicePublicKeyPath);
        JWT::$leeway = 0;
    }

    protected function aiServiceToken(string $tenantId, string $threadId): string
    {
        $now = time();

        return JWT::encode([
            'iss' => 'kitchenops-ai',
            'aud' => 'kitchenops-api',
            'tenant_id' => $tenantId,
            'thread_id' => $threadId,
            'iat' => $now,
            'nbf' => $now,
            'exp' => $now + 60,
        ], self::$aiServicePrivateKey, 'RS256');
    }

    private static function generatePrivateKey(): string
    {
        $options = ['private_key_bits' => 2048, 'private_key_type' => OPENSSL_KEYTYPE_RSA];
        foreach ([getenv('OPENSSL_CONF') ?: null, dirname(PHP_BINARY) . '/extras/ssl/openssl.cnf',
            'C:/Program Files/Git/usr/ssl/openssl.cnf', 'C:/Program Files/Git/mingw64/etc/ssl/openssl.cnf'] as $path) {
            if ($path !== null && is_file($path)) {
                $options['config'] = $path;
                break;
            }
        }

        $key = openssl_pkey_new($options);
        if ($key === false || !openssl_pkey_export($key, $pem, null, $options)) {
            throw new \RuntimeException('Cannot generate a test RSA key: ' . (openssl_error_string() ?: 'unknown OpenSSL error')
                . '. On Windows set OPENSSL_CONF to the path of openssl.cnf.');
        }

        return $pem;
    }
}
