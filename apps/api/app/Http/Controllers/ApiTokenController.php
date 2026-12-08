<?php

namespace App\Http\Controllers;

use App\Auth\JwtIssuer;
use Illuminate\Http\Exceptions\HttpResponseException;
use Illuminate\Http\JsonResponse;
use Illuminate\Http\Request;
use Illuminate\Support\Carbon;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Log;

class ApiTokenController extends Controller
{
    public function exchange(Request $request, JwtIssuer $issuer): JsonResponse
    {
        $token = $request->bearerToken();
        if ($token === null || !preg_match('/\Akops_[0-9a-f]{64}\z/', $token)) {
            return $this->unauthorized();
        }

        $rows = DB::select('SELECT * FROM auth_find_api_token(?)', [hash('sha256', $token)]);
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
            $updated = DB::update(
                'UPDATE api_tokens SET last_used_at = now(), updated_at = now()
                 WHERE id = ? AND revoked_at IS NULL AND expires_at > clock_timestamp()',
                [$row->id]
            );
            if ($updated === 0) {
                $current = DB::selectOne('SELECT id, user_id, revoked_at, expires_at FROM api_tokens WHERE id = ?', [$row->id]);
                return ($current ? $this->checkStatus($current) : null) ?? $this->unauthorized();
            }

            $issuedAt = now()->timestamp;
            $remaining = Carbon::parse($row->expires_at)->timestamp - $issuedAt;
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
        if (Carbon::parse($row->expires_at)->lte(now())) {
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
