<?php

declare(strict_types=1);

namespace App\Support;

/** Piccole funzioni di testo con la stessa semantica di Python. */
final class Py
{
    /** Caratteri per cui str.isspace() è vero. */
    private const SPACE = '[\x{9}-\x{d}\x{1c}-\x{20}\x{85}\x{a0}\x{1680}\x{2000}-\x{200a}\x{2028}\x{2029}\x{202f}\x{205f}\x{3000}]';

    public static function strip(string $value): string
    {
        return (string) preg_replace('/^' . self::SPACE . '+|' . self::SPACE . '+$/u', '', $value);
    }

    public static function lstrip(string $value): string
    {
        return (string) preg_replace('/^' . self::SPACE . '+/u', '', $value);
    }

    public static function fold(string $value): string
    {
        return mb_convert_case($value, MB_CASE_FOLD, 'UTF-8');
    }
}
