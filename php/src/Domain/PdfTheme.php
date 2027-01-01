<?php

declare(strict_types=1);

namespace App\Domain;

/**
 * Colori di un PDF (services/pdf.py, _Theme), come [rosso, verde, blu].
 * Un riempimento a null non consuma inchiostro.
 */
final class PdfTheme
{
    public const STYLES = ['bw', 'color'];

    /**
     * @param array{int, int, int} $ink
     * @param array{int, int, int} $muted
     * @param array{int, int, int} $line
     * @param array{int, int, int} $bannerAccent
     * @param array{int, int, int} $tonalityInk
     * @param array{int, int, int}|null $bannerFill
     * @param array{int, int, int}|null $songFill
     * @param array{int, int, int}|null $tonalityFill
     * @param array{int, int, int}|null $footerFill
     */
    private function __construct(
        public readonly array $ink,
        public readonly array $muted,
        public readonly array $line,
        public readonly array $bannerAccent,
        public readonly array $tonalityInk,
        public readonly ?array $bannerFill = null,
        public readonly ?array $songFill = null,
        public readonly ?array $tonalityFill = null,
        public readonly ?array $footerFill = null,
        public readonly bool $showLogo = false,
    ) {
    }

    public static function get(string $style): self
    {
        if ($style !== 'color') {
            return new self([0, 0, 0], [0x55, 0x55, 0x55], [0x99, 0x99, 0x99], [0x55, 0x55, 0x55], [0, 0, 0]);
        }

        // Azzurro e rosa del sito schiariti, blu notte per i testi e lampone per gli accenti.
        return new self(
            ink: [0x1E, 0x2F, 0x4A],
            muted: [0x5F, 0x6B, 0x7C],
            line: [0xE6, 0xC3, 0xCA],
            bannerAccent: [0xA6, 0x3A, 0x50],
            tonalityInk: [0xFF, 0xFF, 0xFF],
            bannerFill: [0xD3, 0xE8, 0xF3],
            songFill: [0xFB, 0xE6, 0xEA],
            tonalityFill: [0xA6, 0x3A, 0x50],
            footerFill: [0xFB, 0xE6, 0xEA],
            showLogo: true,
        );
    }
}
