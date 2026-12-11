<?php

namespace Tests\Unit;

use App\Support\Timestamp;
use InvalidArgumentException;
use PHPUnit\Framework\Attributes\DataProvider;
use PHPUnit\Framework\TestCase;

class TimestampTest extends TestCase
{
    public static function postgresTimestamps(): array
    {
        return [
            'utc, whole seconds' => ['2026-12-11 08:34:05+00', '2026-12-11T08:34:05Z'],
            'microseconds are dropped' => ['2026-12-11 08:34:05.987654+00', '2026-12-11T08:34:05Z'],
            'other offset is converted to utc' => ['2026-12-11 10:34:05+02', '2026-12-11T08:34:05Z'],
            'offset with minutes' => ['2026-12-11 03:04:05-05:30', '2026-12-11T08:34:05Z'],
            'conversion crosses midnight' => ['2026-12-12 01:00:00+02', '2026-12-11T23:00:00Z'],
        ];
    }

    #[DataProvider('postgresTimestamps')]
    public function test_postgres_text_becomes_iso_8601_in_utc(string $value, string $expected): void
    {
        $this->assertSame($expected, Timestamp::toUtcIso8601($value));
    }

    public function test_null_stays_null(): void
    {
        $this->assertNull(Timestamp::toUtcIso8601(null));
    }

    public static function invalidValues(): array
    {
        // Carbon alone would read '' and '  ' as "now"; the guard makes them fail loudly.
        return [
            'empty' => [''],
            'whitespace' => ['   '],
            'garbage' => ['not a timestamp'],
        ];
    }

    #[DataProvider('invalidValues')]
    public function test_invalid_values_throw(string $value): void
    {
        $this->expectException(InvalidArgumentException::class);

        Timestamp::toUtcIso8601($value);
    }
}
