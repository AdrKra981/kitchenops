<?php

namespace App\Http\Controllers;

use App\Auth\JwtIssuer;
use App\Auth\Scopes;
use App\Support\Timestamp;
use Illuminate\Http\Exceptions\HttpResponseException;
use Illuminate\Http\JsonResponse;
use Illuminate\Http\Request;
use Illuminate\Http\Response;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Log;
use Illuminate\Support\Str;
use Illuminate\Validation\Rule;

class ApiTokenController extends Controller
{
    private const MAX_ACTIVE_TOKENS = 10;

    public function store(Request $request): JsonResponse
    {
        $data = $request->validate([
            'name' => ['required', 'string', 'min:1', 'max:100'],
            'scopes' => ['required', 'array', 'min:1'],
            'scopes.*' => ['required', 'string', 'distinct', Rule::in(Scopes::PERSONAL_TOKEN)],
            'expires_in_days' => ['sometimes', 'required', 'integer', 'between:1,90'],
        ]);

        return $this->inTenantTransaction($request, function ($userId) use ($data) {
            $user = DB::selectOne('SELECT id FROM users WHERE id = ? FOR UPDATE', [$userId]);
            abort_if($user === null, 404);

            $activeCount = DB::table('api_tokens')->where('user_id', $userId)
                ->whereNull('revoked_at')->whereRaw('expires_at > statement_timestamp()')->count();
            if ($activeCount >= self::MAX_ACTIVE_TOKENS) {
                return response()->json([
                    'message' => 'You already have ' . self::MAX_ACTIVE_TOKENS . ' active tokens. Revoke one before creating another.',
                ], 422);
            }

            $token = 'kops_' . bin2hex(random_bytes(32));
            $scopes = array_values($data['scopes']);
            $row = DB::selectOne(
                'INSERT INTO api_tokens (user_id, name, token_prefix, token_hash, scopes, expires_at)
                 VALUES (?, ?, ?, ?, ?::text[], now() + make_interval(days => ?))
                 RETURNING id, name, token_prefix, expires_at',
                [$userId, $data['name'], substr($token, 0, 12), hash('sha256', $token),
                    '{' . implode(',', $scopes) . '}', $data['expires_in_days'] ?? 30]
            );

            $row->expires_at = Timestamp::toUtcIso8601($row->expires_at);

            return response()->json([...((array) $row), 'scopes' => $scopes, 'token' => $token], 201);
        });
    }

    public function index(Request $request): JsonResponse
    {
        return $this->inTenantTransaction($request, function ($userId) {
            $rows = DB::select(
                'SELECT id, name, token_prefix, scopes, expires_at, last_used_at, revoked_at
                 FROM api_tokens WHERE user_id = ? ORDER BY created_at DESC, id DESC',
                [$userId]
            );
            foreach ($rows as $row) {
                $row->scopes = explode(',', trim($row->scopes, '{}'));
                $row->expires_at = Timestamp::toUtcIso8601($row->expires_at);
                $row->last_used_at = Timestamp::toUtcIso8601($row->last_used_at);
                $row->revoked_at = Timestamp::toUtcIso8601($row->revoked_at);
            }

            return response()->json($rows);
        });
    }

    public function destroy(Request $request, string $id): Response
    {
        abort_unless(Str::isUuid($id), 404);

        return $this->inTenantTransaction($request, function ($userId) use ($id) {
            $updated = DB::update(
                'UPDATE api_tokens SET revoked_at = now(), updated_at = now()
                 WHERE id = ? AND user_id = ? AND revoked_at IS NULL',
                [$id, $userId]
            );
            if ($updated === 0) {
                abort_unless(DB::table('api_tokens')->where('id', $id)->where('user_id', $userId)->exists(), 404);
            }

            return response()->noContent();
        });
    }

    private function inTenantTransaction(Request $request, callable $operation): JsonResponse|Response
    {
        return DB::transaction(function () use ($request, $operation) {
            DB::select("SELECT set_config('app.tenant_id', ?, true)", [$request->attributes->get('tenant_id')]);
            return $operation($request->attributes->get('user_id'));
        });
    }

    public function exchange(Request $request, JwtIssuer $issuer): JsonResponse
    {
        $token = $request->bearerToken();
        if ($token === null || !preg_match('/\Akops_[0-9a-f]{64}\z/', $token)) {
            return $this->unauthorized();
        }

        $rows = DB::select('SELECT *, expires_at <= clock_timestamp() AS expired FROM auth_find_api_token(?)', [hash('sha256', $token)]);
        $row = $rows[0] ?? null;
        if ($row === null) {
            Log::info('Unknown personal access token.');
            return $this->unauthorized();
        }

        if ($failure = $this->checkStatus($row)) {
            return $failure;
        }

        return DB::transaction(function () use ($row, $issuer) {
            DB::select("SELECT set_config('app.tenant_id', ?, true)", [$row->tenant_id]);
            // Recheck validity on update in case the PAT was revoked after lookup.
            $updated = DB::selectOne(
                'WITH updated AS (
                     UPDATE api_tokens SET last_used_at = now(), updated_at = now()
                     WHERE id = ? AND revoked_at IS NULL AND expires_at > clock_timestamp()
                     RETURNING expires_at, clock_timestamp() AS issued_at
                 )
                 SELECT floor(extract(epoch FROM issued_at))::bigint AS issued_at,
                        floor(extract(epoch FROM expires_at - issued_at))::int AS remaining_seconds
                 FROM updated',
                [$row->id],
                false
            );
            if ($updated === null) {
                $current = DB::selectOne('SELECT id, user_id, revoked_at, expires_at <= clock_timestamp() AS expired FROM api_tokens WHERE id = ?', [$row->id]);
                return ($current ? $this->checkStatus($current) : null) ?? $this->unauthorized();
            }

            $issuedAt = (int) $updated->issued_at;
            $remaining = (int) $updated->remaining_seconds;
            if ($remaining <= 0) {
                // Roll back the usage update when no whole JWT second remains.
                throw new HttpResponseException($this->expired($row));
            }
            $ttl = min(300, $issuer->ttl(), $remaining);
            $scopes = explode(',', trim($row->scopes, '{}'));
            $jwt = $issuer->issue($row->user_id, $row->tenant_id, $scopes, ['token_id' => $row->id], $ttl, $issuedAt);

            return response()->json([
                'token' => $jwt,
                'token_type' => 'Bearer',
                'expires_in' => $ttl,
            ]);
        });
    }

    private function checkStatus(object $row): ?JsonResponse
    {
        $context = ['token_id' => $row->id, 'user_id' => $row->user_id];
        if ($row->revoked_at !== null) {
            Log::warning('Revoked personal access token.', $context);
            return $this->unauthorized('token_revoked');
        }
        if ($row->expired) {
            return $this->expired($row);
        }

        return null;
    }

    private function expired(object $row): JsonResponse
    {
        Log::info('Expired personal access token.', ['token_id' => $row->id, 'user_id' => $row->user_id]);
        return $this->unauthorized('token_expired');
    }

    private function unauthorized(?string $code = null): JsonResponse
    {
        $body = ['message' => 'Invalid authentication credentials'];
        if ($code !== null) {
            $body['code'] = $code;
        }

        return response()->json($body, 401, ['WWW-Authenticate' => 'Bearer']);
    }
}
