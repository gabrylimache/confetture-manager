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
     * @param array{int, int, int}|null $bannerFill
     * @param array{int, int, int}|null $songFill
     * @param array{int, int, int}|null $rowFill
     * @param array{int, int, int}|null $tonalityFill
     * @param array{int, int, int}|null $footerFill
     */
    private function __construct(
        public readonly array $ink,
        public readonly array $muted,
        public readonly array $line,
        public readonly array $bannerAccent,
        public readonly ?array $bannerFill = null,
        public readonly ?array $songFill = null,
        public readonly ?array $rowFill = null,
        public readonly ?array $tonalityFill = null,
        public readonly ?array $footerFill = null,
        public readonly bool $showLogo = false,
    ) {
    }

    public static function get(string $style): self
    {
        if ($style !== 'color') {
            return new self([0, 0, 0], [0x55, 0x55, 0x55], [0x99, 0x99, 0x99], [0x55, 0x55, 0x55]);
        }

        // Rosa, azzurro e giallo sono primary, secondary e accent di index.css.
        return new self(
            ink: [0x1F, 0x27, 0x30],
            muted: [0x5B, 0x65, 0x70],
            line: [0xE5, 0xA3, 0xB0],
            bannerAccent: [0x1F, 0x27, 0x30],
            bannerFill: [0x87, 0xCE, 0xEB],
            songFill: [0xFF, 0xC0, 0xCB],
            rowFill: [0xFF, 0xF5, 0xF7],
            tonalityFill: [0xFF, 0xFF, 0x00],
            footerFill: [0xFF, 0xC0, 0xCB],
            showLogo: true,
        );
    }
}
