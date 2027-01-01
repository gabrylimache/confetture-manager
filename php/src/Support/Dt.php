<?php

declare(strict_types=1);

namespace App\Support;

/** Date e orari serializzati come Pydantic (backend Python su SQLite). */
final class Dt
{
    /**
     * DATETIME di MySQL → ISO 8601. Senza fuso come le date «ingenue» lette da
     * SQLite; con `Z` quando il Python le marca esplicitamente come UTC.
     * I microsecondi compaiono solo se diversi da zero, come in Pydantic.
     */
    public static function iso(?string $value, bool $utc = false): ?string
    {
        if ($value === null) {
            return null;
        }
        [$date, $time] = explode(' ', $value) + [1 => '00:00:00'];
        [$seconds, $micro] = explode('.', $time) + [1 => ''];
        $micro = rtrim($micro, '0') === '' ? '' : '.' . str_pad($micro, 6, '0');

        return $date . 'T' . $seconds . $micro . ($utc ? 'Z' : '');
    }
}
