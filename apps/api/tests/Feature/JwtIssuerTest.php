<?php

namespace Tests\Feature;

use App\Auth\JwtIssuer;
use App\Auth\Scopes;
use Firebase\JWT\JWT;
use Firebase\JWT\Key;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\Route;
use InvalidArgumentException;
use Tests\TestCase;

class JwtIssuerTest extends TestCase
{
    private const USER = '00000000-0000-0000-0000-0000000000d1';
    private const TENANT = '00000000-0000-0000-0000-00000000000a';

    private static ?string $privateKey = null;
    private string $privateKeyPath;
    private string $publicKeyPath;

    protected function setUp(): void
    {
        parent::setUp();

        self::$privateKey ??= self::newPrivateKey();
        $this->privateKeyPath = tempnam(sys_get_temp_dir(), 'jwt_priv_');
        file_put_contents($this->privateKeyPath, self::$privateKey);

        $this->publicKeyPath = tempnam(sys_get_temp_dir(), 'jwt_pub_');
        file_put_contents($this->publicKeyPath, openssl_pkey_get_details(openssl_pkey_get_private(self::$privateKey))['key']);

        config([
            'jwt.private_key_path' => $this->privateKeyPath,
            'jwt.public_key_path' => $this->publicKeyPath,
            'jwt.issuer' => 'kitchenops-api',
            'jwt.audiences' => ['kitchenops-api', 'kitchenops-ai'],
            'jwt.api_audience' => 'kitchenops-api',
            'jwt.ttl' => 900,
            'jwt.leeway' => 5,
        ]);
    }

    protected function tearDown(): void
    {
        @unlink($this->privateKeyPath);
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

    private function decode(string $token): object
    {
        $public = openssl_pkey_get_details(openssl_pkey_get_private(self::$privateKey))['key'];

        return JWT::decode($token, new Key($public, 'RS256'));
    }

    public function test_login_token_carries_all_scopes_as_space_separated_string(): void
    {
        $claims = $this->decode((new JwtIssuer)->issue(self::USER, self::TENANT, Scopes::ALL));

        $this->assertSame('kitchenops-api', $claims->iss);
        $this->assertSame(['kitchenops-api', 'kitchenops-ai'], $claims->aud);
        $this->assertSame(self::USER, $claims->sub);
        $this->assertSame(self::TENANT, $claims->tenant_id);
        $this->assertSame(implode(' ', Scopes::ALL), $claims->scope);
        $this->assertIsInt($claims->exp);
        $this->assertSame(900, $claims->exp - $claims->iat);
    }

    public function test_extra_claims_are_top_level(): void
    {
        $claims = $this->decode((new JwtIssuer)->issue(self::USER, self::TENANT, ['stock:read'], ['token_id' => 'tok-1']));

        $this->assertSame('tok-1', $claims->token_id);
        $this->assertSame('stock:read', $claims->scope);
        $this->assertObjectNotHasProperty('extra_claims', $claims);
    }

    public function test_extra_claims_cannot_override_reserved_ones(): void
    {
        $this->expectException(InvalidArgumentException::class);

        (new JwtIssuer)->issue(self::USER, self::TENANT, ['stock:read'], ['exp' => time() + 999999]);
    }

    public function test_empty_or_unknown_scopes_are_rejected(): void
    {
        foreach ([[], ['orders:delete'], ['stock:read orders:approve']] as $scopes) {
            try {
                (new JwtIssuer)->issue(self::USER, self::TENANT, $scopes);
                $this->fail('Expected InvalidArgumentException for ' . json_encode($scopes));
            } catch (InvalidArgumentException) {
                $this->addToAssertionCount(1);
            }
        }
    }

    public function test_personal_token_scopes_never_include_approval_or_token_management(): void
    {
        $this->assertNotContains('orders:approve', Scopes::PERSONAL_TOKEN);
        $this->assertNotContains('tokens:manage', Scopes::PERSONAL_TOKEN);
        $this->assertSame([], array_diff(Scopes::PERSONAL_TOKEN, Scopes::ALL));
    }

    public function test_missing_private_key_is_a_server_error(): void
    {
        config(['jwt.private_key_path' => $this->privateKeyPath . '.missing']);

        $this->expectException(\RuntimeException::class);
        (new JwtIssuer)->issue(self::USER, self::TENANT, ['stock:read']);
    }

    public function test_issued_token_is_accepted_by_the_user_middleware(): void
    {
        // Round trip: issuer and verifier read different config keys, so each can pass its own tests and still disagree.
        Route::middleware('auth.user')->get('/_test/issuer-round-trip', fn (Request $request) => response()->json([
            'tenant_id' => $request->attributes->get('tenant_id'),
            'user_id' => $request->attributes->get('user_id'),
        ]));
        $token = (new JwtIssuer)->issue(self::USER, self::TENANT, Scopes::ALL);

        $this->getJson('/_test/issuer-round-trip', ['Authorization' => "Bearer {$token}"])
            ->assertOk()
            ->assertExactJson(['tenant_id' => self::TENANT, 'user_id' => self::USER]);
    }

    public function test_non_positive_ttl_fails_loudly_instead_of_issuing_dead_tokens(): void
    {
        foreach ([0, -60] as $ttl) {
            config(['jwt.ttl' => $ttl]);
            try {
                (new JwtIssuer)->issue(self::USER, self::TENANT, ['stock:read']);
                $this->fail("Expected an exception for ttl {$ttl}");
            } catch (\RuntimeException) {
                $this->addToAssertionCount(1);
            }
        }
    }

    public function test_audiences_without_the_api_audience_fail_loudly(): void
    {
        config(['jwt.audiences' => ['kitchenops-ai']]);

        $this->expectException(\RuntimeException::class);
        (new JwtIssuer)->issue(self::USER, self::TENANT, ['stock:read']);
    }

    public function test_non_uuid_user_or_tenant_is_rejected(): void
    {
        foreach ([['', self::TENANT], [self::USER, 'tenant-a']] as [$user, $tenant]) {
            try {
                (new JwtIssuer)->issue($user, $tenant, ['stock:read']);
                $this->fail('Expected InvalidArgumentException');
            } catch (InvalidArgumentException) {
                $this->addToAssertionCount(1);
            }
        }
    }
}
