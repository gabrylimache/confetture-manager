<?php

declare(strict_types=1);

namespace App\Domain;

/** Famiglia strumentale dedotta dal nome dello slot (services/slot_families.py). */
final class SlotFamilies
{
    /** @return array{family: string, is_vocal: bool, is_required: bool} */
    public static function propose(string $displayName): array
    {
        $normalized = mb_convert_case($displayName, MB_CASE_FOLD, 'UTF-8');
        $has = static fn (string ...$keywords): bool => array_reduce(
            $keywords,
            static fn (bool $found, string $keyword): bool => $found || str_contains($normalized, $keyword),
            false,
        );

        [$family, $isVocal] = match (true) {
            $has('cori', 'coro') => ['Cori', true],
            $has('voce', 'cant', 'vocal') => ['Voce', true],
            $has('chitarr') => ['Chitarra', false],
            $has('batter') => ['Batteria', false],
            $has('bass') => ['Basso', false],
            $has('tastier', 'piano', 'synth', 'organo') => ['Tastiere', false],
            $has('sax') => ['Sax', false],
            default => [$displayName, false],
        };

        return ['family' => $family, 'is_vocal' => $isVocal, 'is_required' => !str_contains($normalized, 'opzional')];
    }

    /**
     * Famiglia scelta dall'admin (suggerimento) oppure dedotta dal nome.
     *
     * @return array{family: string, is_vocal: bool, is_required: bool}
     */
    public static function for(string $displayName, ?string $family): array
    {
        $fromName = self::propose($displayName);
        if ($family === null) {
            return $fromName;
        }

        return ['family' => $family, 'is_vocal' => self::propose($family)['is_vocal'], 'is_required' => $fromName['is_required']];
    }
}
