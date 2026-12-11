<?php

namespace App\Support;

use Carbon\CarbonImmutable;
use InvalidArgumentException;

final class Timestamp
{
    public static function toUtcIso8601(?string $value): ?string
    {
        if ($value === null) {
            return null;
        }

        if (trim($value) === '') {
            throw new InvalidArgumentException('Expected a non-empty timestamp.');
        }

        return CarbonImmutable::parse($value)->utc()->toIso8601ZuluString();
    }
}
