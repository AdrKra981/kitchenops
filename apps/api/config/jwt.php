<?php

return [
    'private_key_path' => storage_path(env('JWT_PRIVATE_KEY_PATH', 'keys/jwt-private.pem')),
    'issuer'           => env('JWT_ISSUER', 'kitchenops-api'),
    'audience'         => env('JWT_AUDIENCE', 'kitchenops-ai'),
    'ttl'              => (int) env('JWT_TTL', 900),
];
