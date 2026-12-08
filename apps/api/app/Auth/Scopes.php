<?php

namespace App\Auth;

final class Scopes
{
    // Granted to every login token.
    public const ALL = ['stock:read', 'documents:read', 'orders:propose', 'orders:approve', 'tokens:manage'];

    // Allowed for personal access tokens; must match the api_tokens_scopes_check constraint.
    public const PERSONAL_TOKEN = ['stock:read', 'documents:read', 'orders:propose'];
}
