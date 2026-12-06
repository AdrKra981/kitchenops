<?php

return [
    'private_key_path' => storage_path(env('JWT_PRIVATE_KEY_PATH', 'keys/jwt-private.pem')),
    'issuer'           => env('JWT_ISSUER', 'kitchenops-api'),
    'audience'         => env('JWT_AUDIENCE', 'kitchenops-ai'),
    'ttl'              => (int) env('JWT_TTL', 900),
    'ai_public_key_path' => storage_path(env('AI_SERVICE_PUBLIC_KEY_PATH', 'keys/ai_public.pem')),
    'ai_issuer'          => env('AI_SERVICE_ISSUER', 'kitchenops-ai'),
    'ai_audience'        => env('AI_SERVICE_AUDIENCE', 'kitchenops-api'),
    'leeway'             => (int) env('JWT_LEEWAY', 5),
];
