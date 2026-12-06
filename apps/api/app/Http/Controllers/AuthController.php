<?php

namespace App\Http\Controllers;

use Firebase\JWT\JWT;
use Illuminate\Http\JsonResponse;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Hash;

class AuthController extends Controller
{
    // A Bcrypt-compliant hash dummy (cost=12), used to equalize response times (timing attack) when a user with a given email address does not exist in the database.
    private const DUMMY_HASH = '$2y$12$XpfIdUSKaaRi.bzAycWZauL5pIZmzBzO1Mhb4Bnwp.P5UMPMO7T.i';

    public function login(Request $request): JsonResponse
    {
        $validated = $request->validate([
            'email'    => ['required', 'email'],
            'password' => ['required', 'string'],
        ]);

        $users = DB::select('SELECT * FROM auth_find_user(?)', [$validated['email']]);
        $user = $users[0] ?? null;

        // If the user does not exist, we verify a dummy hash to ensure that the execution time of the hashing operation remains constant and does not reveal the existence of an account (user enumeration).
        $passwordHash = $user ? $user->password : self::DUMMY_HASH;
        $passwordValid = Hash::check($validated['password'], $passwordHash);

        if (!$user || !$passwordValid) {
            return response()->json([
                'message' => 'Invalid credentials.',
            ], 401);
        }

        $keyPath = config('jwt.private_key_path');
        if (!is_readable($keyPath)) {
            throw new \RuntimeException('JWT private key not found or not readable.');
        }
        $privateKey = file_get_contents($keyPath);

        $now = time();
        $ttl = config('jwt.ttl');

        $payload = [
            'iss'       => config('jwt.issuer'),
            'aud'       => config('jwt.audiences'),
            'sub'       => (string) $user->id,
            'tenant_id' => (string) $user->tenant_id,
            'iat'       => $now,
            'nbf'       => $now,
            'exp'       => $now + $ttl,
        ];

        $token = JWT::encode($payload, $privateKey, 'RS256');

        return response()->json([
            'token'      => $token,
            'token_type' => 'Bearer',
            'expires_in' => $ttl,
        ]);
    }
}
