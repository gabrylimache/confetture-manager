<?php

declare(strict_types=1);

namespace App\Support;

final class Clock
{
    /** Ora attuale in UTC nel formato DATETIME(6) di MySQL. */
    public static function nowUtc(): string
    {
        return (new \DateTimeImmutable('now', new \DateTimeZone('UTC')))->format('Y-m-d H:i:s.u');
    }
}
