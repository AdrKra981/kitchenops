<?php

namespace Tests\Feature;

use Firebase\JWT\JWT;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\Route;
use Tests\TestCase;

class VerifyAiServiceTokenTest extends TestCase
{
    private const TENANT = '00000000-0000-0000-0000-00000000000a';
    private const THREAD = '8f14e45f-ceea-467a-9575-6a1b2c3d4e5f';
    private const URI = '/_test/ai-service';

    private static string $aiPrivate;
    private static string $otherPrivate;
    private string $publicKeyPath;

    public static function setUpBeforeClass(): void
    {
        parent::setUpBeforeClass();
        self::$aiPrivate = self::newPrivateKey();
        self::$otherPrivate = self::newPrivateKey();
    }

    protected function setUp(): void
    {
        parent::setUp();

        $details = openssl_pkey_get_details(openssl_pkey_get_private(self::$aiPrivate));
        $this->publicKeyPath = tempnam(sys_get_temp_dir(), 'ai_pub_');
        file_put_contents($this->publicKeyPath, $details['key']);

        config([
            'jwt.ai_public_key_path' => $this->publicKeyPath,
            'jwt.ai_issuer' => 'kitchenops-ai',
            'jwt.ai_audience' => 'kitchenops-api',
            'jwt.leeway' => 5,
        ]);

        Route::middleware('ai.service')->post(self::URI, fn(Request $request) => response()->json([
            'tenant_id' => $request->attributes->get('tenant_id'),
            'thread_id' => $request->attributes->get('thread_id'),
        ]));
    }

    protected function tearDown(): void
    {
        @unlink($this->publicKeyPath);
        JWT::$leeway = 0;
        parent::tearDown();
    }

    private static function newPrivateKey(): string
    {
        $options = ['private_key_bits' => 2048, 'private_key_type' => OPENSSL_KEYTYPE_RSA];
        $config = self::opensslConfigPath();
        if ($config !== null) {
            $options['config'] = $config;
        }

        $key = openssl_pkey_new($options);
        if ($key === false || !openssl_pkey_export($key, $pem, null, $options)) {
            throw new \RuntimeException('Cannot generate a test RSA key: ' . (openssl_error_string() ?: 'unknown OpenSSL error')
                . '. On Windows set OPENSSL_CONF to the path of openssl.cnf.');
        }

        return $pem;
    }

    // Windows PHP builds often cannot locate openssl.cnf on their own, so key generation fails.
    private static function opensslConfigPath(): ?string
    {
        $candidates = [
            getenv('OPENSSL_CONF') ?: null,
            dirname(PHP_BINARY) . '/extras/ssl/openssl.cnf',
            'C:/Program Files/Git/usr/ssl/openssl.cnf',
            'C:/Program Files/Git/mingw64/etc/ssl/openssl.cnf',
        ];
        foreach ($candidates as $path) {
            if ($path !== null && is_file($path)) {
                return $path;
            }
        }

        return null;
    }

    private function claims(array $overrides = [], array $without = []): array
    {
        $now = time();
        $claims = array_merge([
            'iss' => 'kitchenops-ai',
            'aud' => 'kitchenops-api',
            'tenant_id' => self::TENANT,
            'thread_id' => self::THREAD,
            'iat' => $now,
            'nbf' => $now,
            'exp' => $now + 60,
        ], $overrides);

        return array_diff_key($claims, array_flip($without));
    }

    private function token(array $claims, ?string $privateKey = null): string
    {
        return JWT::encode($claims, $privateKey ?? self::$aiPrivate, 'RS256');
    }

    private function callWith(?string $token)
    {
        $headers = $token === null ? [] : ['Authorization' => "Bearer {$token}"];

        return $this->postJson(self::URI, [], $headers);
    }

    public function test_valid_token_passes_and_exposes_tenant_and_thread(): void
    {
        $this->callWith($this->token($this->claims()))
            ->assertOk()
            ->assertExactJson(['tenant_id' => self::TENANT, 'thread_id' => self::THREAD]);
    }

    public function test_missing_token_is_rejected(): void
    {
        $this->callWith(null)
            ->assertUnauthorized()
            ->assertHeader('WWW-Authenticate', 'Bearer');
    }

    public function test_garbage_token_is_rejected(): void
    {
        $this->callWith('not.a.jwt')->assertUnauthorized();
    }

    public function test_token_signed_with_another_key_is_rejected(): void
    {
        $this->callWith($this->token($this->claims(), self::$otherPrivate))->assertUnauthorized();
    }

    public function test_hs256_token_signed_with_public_key_as_secret_is_rejected(): void
    {
        $token = JWT::encode($this->claims(), file_get_contents($this->publicKeyPath), 'HS256');

        $this->callWith($token)->assertUnauthorized();
    }

    public function test_alg_none_token_is_rejected(): void
    {
        $b64 = fn(array $part) => rtrim(strtr(base64_encode(json_encode($part)), '+/', '-_'), '=');
        $token = $b64(['alg' => 'none', 'typ' => 'JWT']) . '.' . $b64($this->claims()) . '.';

        $this->callWith($token)->assertUnauthorized();
    }

    public function test_expired_token_is_rejected(): void
    {
        $past = time() - 120;

        $this->callWith($this->token($this->claims(['iat' => $past, 'nbf' => $past, 'exp' => $past + 60])))
            ->assertUnauthorized();
    }

    public function test_token_without_exp_is_rejected(): void
    {
        $this->callWith($this->token($this->claims(without: ['exp'])))->assertUnauthorized();
    }

    public function test_user_token_audience_is_rejected(): void
    {
        $this->callWith($this->token($this->claims(['aud' => 'kitchenops-ai'])))->assertUnauthorized();
    }

    public function test_foreign_issuer_is_rejected(): void
    {
        $this->callWith($this->token($this->claims(['iss' => 'kitchenops-api'])))->assertUnauthorized();
    }

    public function test_missing_or_malformed_tenant_is_rejected(): void
    {
        $this->callWith($this->token($this->claims(without: ['tenant_id'])))->assertUnauthorized();
        $this->callWith($this->token($this->claims(['tenant_id' => 'tenant-a'])))->assertUnauthorized();
    }

    public function test_missing_or_blank_thread_is_rejected(): void
    {
        $this->callWith($this->token($this->claims(without: ['thread_id'])))->assertUnauthorized();
        $this->callWith($this->token($this->claims(['thread_id' => '   '])))->assertUnauthorized();
    }

    public function test_small_clock_skew_is_tolerated(): void
    {
        $aheadBy3s = time() + 3;

        $this->callWith($this->token($this->claims(['iat' => $aheadBy3s, 'nbf' => $aheadBy3s, 'exp' => $aheadBy3s + 60])))
            ->assertOk();
    }

    public function test_clock_skew_beyond_leeway_is_rejected(): void
    {
        $aheadBy30s = time() + 30;

        $this->callWith($this->token($this->claims(['iat' => $aheadBy30s, 'nbf' => $aheadBy30s, 'exp' => $aheadBy30s + 60])))
            ->assertUnauthorized();
    }

    public function test_missing_public_key_is_a_server_error_not_401(): void
    {
        config(['jwt.ai_public_key_path' => $this->publicKeyPath . '.missing']);

        $this->callWith($this->token($this->claims()))->assertServerError();
    }

    public function test_corrupted_public_key_is_a_server_error_not_401(): void
    {
        file_put_contents($this->publicKeyPath, "-----BEGIN PUBLIC KEY-----\nbroken\n-----END PUBLIC KEY-----\n");

        $this->callWith($this->token($this->claims()))->assertServerError();
    }
}
