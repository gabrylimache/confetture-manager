<?php

declare(strict_types=1);

namespace App\Auth;

/**
 * Password admin in argon2id con gli stessi parametri di argon2-cffi
 * (m=65536, t=3, p=4): gli hash creati dal backend Python restano validi.
 */
final class Passwords
{
    private const OPTIONS = ['memory_cost' => 65536, 'time_cost' => 3, 'threads' => 4];

    public static function hash(string $password): string
    {
        return password_hash($password, PASSWORD_ARGON2ID, self::OPTIONS);
    }

    public static function verify(string $password, string $hash): bool
    {
        return password_verify($password, $hash);
    }

    public static function needsRehash(string $hash): bool
    {
        return password_needs_rehash($hash, PASSWORD_ARGON2ID, self::OPTIONS);
    }
}
