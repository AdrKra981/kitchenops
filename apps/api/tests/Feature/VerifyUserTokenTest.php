<?php

namespace Tests\Feature;

use Firebase\JWT\JWT;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\Route;
use Tests\TestCase;

class VerifyUserTokenTest extends TestCase
{
    private const TENANT = '00000000-0000-0000-0000-00000000000a';
    private const USER = '00000000-0000-0000-0000-0000000000d1';
    private const URI = '/_test/user';

    private static string $userPrivate;
    private static string $aiPrivate;
    private string $publicKeyPath;

    public static function setUpBeforeClass(): void
    {
        parent::setUpBeforeClass();
        self::$userPrivate = self::newPrivateKey();
        self::$aiPrivate = self::newPrivateKey();
    }

    protected function setUp(): void
    {
        parent::setUp();

        $details = openssl_pkey_get_details(openssl_pkey_get_private(self::$userPrivate));
        $this->publicKeyPath = tempnam(sys_get_temp_dir(), 'user_pub_');
        file_put_contents($this->publicKeyPath, $details['key']);

        config([
            'jwt.public_key_path' => $this->publicKeyPath,
            'jwt.issuer' => 'kitchenops-api',
            'jwt.api_audience' => 'kitchenops-api',
            'jwt.audiences' => ['kitchenops-api', 'kitchenops-ai'],
            'jwt.leeway' => 5,
        ]);

        Route::middleware('auth.user')->get(self::URI, fn (Request $request) => response()->json([
            'tenant_id' => $request->attributes->get('tenant_id'),
            'user_id' => $request->attributes->get('user_id'),
        ]));
    }

    protected function tearDown(): void
    {
        @unlink($this->publicKeyPath);
        parent::tearDown();
    }

    private static function newPrivateKey(): string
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
            throw new \RuntimeException('Cannot generate a test RSA key: ' . (openssl_error_string() ?: 'unknown error'));
        }

        return $pem;
    }

    private function claims(array $overrides = [], array $without = []): array
    {
        $now = time();
        $claims = array_merge([
            'iss' => 'kitchenops-api',
            'aud' => ['kitchenops-api', 'kitchenops-ai'],
            'sub' => self::USER,
            'tenant_id' => self::TENANT,
            'iat' => $now,
            'nbf' => $now,
            'exp' => $now + 900,
        ], $overrides);

        return array_diff_key($claims, array_flip($without));
    }

    private function callWith(?string $token)
    {
        return $this->getJson(self::URI, $token === null ? [] : ['Authorization' => "Bearer {$token}"]);
    }

    private function token(array $claims, ?string $key = null): string
    {
        return JWT::encode($claims, $key ?? self::$userPrivate, 'RS256');
    }

    public function test_user_token_with_audience_list_passes_and_exposes_tenant_and_user(): void
    {
        $this->callWith($this->token($this->claims()))
            ->assertOk()
            ->assertExactJson(['tenant_id' => self::TENANT, 'user_id' => self::USER]);
    }

    public function test_audience_as_single_string_is_accepted(): void
    {
        $this->callWith($this->token($this->claims(['aud' => 'kitchenops-api'])))->assertOk();
    }

    public function test_old_token_meant_only_for_the_ai_service_is_rejected(): void
    {
        $this->callWith($this->token($this->claims(['aud' => 'kitchenops-ai'])))->assertUnauthorized();
    }

    public function test_audience_with_non_string_entries_is_rejected(): void
    {
        $this->callWith($this->token($this->claims(['aud' => ['kitchenops-api', 42]])))->assertUnauthorized();
        $this->callWith($this->token($this->claims(['aud' => ['x' => 'kitchenops-api']])))->assertUnauthorized();
    }

    public function test_ai_service_token_is_not_a_user_token(): void
    {
        $now = time();
        $serviceToken = $this->token([
            'iss' => 'kitchenops-ai', 'aud' => 'kitchenops-api', 'tenant_id' => self::TENANT,
            'thread_id' => 'thread-1', 'iat' => $now, 'nbf' => $now, 'exp' => $now + 60,
        ], self::$aiPrivate);

        $this->callWith($serviceToken)->assertUnauthorized();
    }

    public function test_each_barrier_on_its_own_rejects(): void
    {
        $this->callWith($this->token($this->claims(['iss' => 'kitchenops-ai'])))->assertUnauthorized();
        $this->callWith($this->token($this->claims(), self::$aiPrivate))->assertUnauthorized();
        $this->callWith($this->token($this->claims(without: ['sub'])))->assertUnauthorized();
    }

    public function test_missing_garbage_expired_and_exp_less_tokens_are_rejected(): void
    {
        $past = time() - 1000;

        $this->callWith(null)->assertUnauthorized()->assertHeader('WWW-Authenticate', 'Bearer');
        $this->callWith('not.a.jwt')->assertUnauthorized();
        $this->callWith($this->token($this->claims(['iat' => $past, 'nbf' => $past, 'exp' => $past + 900])))->assertUnauthorized();
        $this->callWith($this->token($this->claims(without: ['exp'])))->assertUnauthorized();
    }

    public function test_bad_tenant_or_sub_is_rejected(): void
    {
        $this->callWith($this->token($this->claims(['tenant_id' => 'tenant-a'])))->assertUnauthorized();
        $this->callWith($this->token($this->claims(['sub' => '   '])))->assertUnauthorized();
        $this->callWith($this->token($this->claims(['sub' => 42])))->assertUnauthorized();
    }

    public function test_hs256_signed_with_public_key_is_rejected(): void
    {
        $token = JWT::encode($this->claims(), file_get_contents($this->publicKeyPath), 'HS256');

        $this->callWith($token)->assertUnauthorized();
    }

    public function test_small_clock_skew_is_tolerated_and_leeway_is_restored(): void
    {
        JWT::$leeway = 0;
        $ahead = time() + 3;

        $this->callWith($this->token($this->claims(['iat' => $ahead, 'nbf' => $ahead])))->assertOk();
        $this->assertSame(0, JWT::$leeway);
    }

    public function test_corrupted_public_key_is_a_server_error(): void
    {
        file_put_contents($this->publicKeyPath, "-----BEGIN PUBLIC KEY-----\nbroken\n-----END PUBLIC KEY-----\n");

        $this->callWith($this->token($this->claims()))->assertServerError();
    }

    public function test_login_config_issues_tokens_for_both_services(): void
    {
        $this->assertSame(['kitchenops-api', 'kitchenops-ai'], config('jwt.audiences'));
    }
}
