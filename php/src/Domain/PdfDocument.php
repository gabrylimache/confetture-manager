<?php

declare(strict_types=1);

namespace App\Domain;

/** Pagina A4 della scaletta: margini, intestazione, invito in fondo (pdf.py, _on_page). */
final class PdfDocument extends \tFPDF
{
    public const MM = 72 / 25.4;
    public const LOGO = __DIR__ . '/../../resources/logo.png';
    private const MARGIN = 16 * self::MM;
    private const SITE_LABEL = 'confetturejams.com';
    private const SITE_URL = 'https://confetturejams.com';
    private const INSTAGRAM_HANDLE = '@confetture.jams';
    private const INSTAGRAM_URL = 'https://www.instagram.com/confetture.jams/';

    public string $headerName = '';
    public string $headerDate = '';
    public string $footerPublished = '';

    public function __construct(public readonly PdfTheme $theme)
    {
        parent::__construct('P', 'pt', 'A4');
        $fonts = dirname(__DIR__, 2) . '/resources/fonts/';
        $this->fontpath = $fonts;
        $this->AddFont('Vera', '', 'Vera.ttf', true);
        $this->AddFont('Vera', 'I', 'VeraIt.ttf', true);
        $this->AddFont('Vera', 'B', 'VeraBd.ttf', true);
        $this->AddFont('Vera', 'BI', 'VeraBI.ttf', true);
        $this->SetMargins(self::MARGIN, 14 * self::MM, self::MARGIN);
        $this->SetAutoPageBreak(false, 26 * self::MM);
        // Cell() aggiunge un rientro proprio: qui le posizioni sono già esatte.
        $this->cMargin = 0;
        $this->SetCompression(false);
        $this->SetCreator('Confetture Manager', true);
        $this->SetAuthor('Confetture Manager', true);
    }

    public function Header(): void
    {
        if ($this->PageNo() === 1) {
            return;
        }
        $right = $this->w - $this->rMargin;
        $y = 11 * self::MM;
        $this->ink($this->theme->ink);
        $this->SetFont('Vera', 'B', 9);
        $this->Text($this->lMargin, $y, $this->wrap($this->headerName, $this->contentWidth() - 80)[0]);
        $this->SetFont('Vera', '', 8);
        $this->Text($right - $this->GetStringWidth($this->headerDate), $y, $this->headerDate);
        $this->stroke($this->theme->line, 0.6);
        $this->Line($this->lMargin, $y + 5, $right, $y + 5);
    }

    public function Footer(): void
    {
        $this->invitation();
        $y = $this->h - 8 * self::MM;
        $this->ink($this->theme->muted);
        $this->SetFont('Vera', '', 7);
        $this->Text($this->lMargin, $y, 'Pubblicato: ' . $this->footerPublished);
        $page = 'Pagina ' . $this->PageNo();
        $this->Text($this->w - $this->rMargin - $this->GetStringWidth($page), $y, $page);
    }

    /** Fascia in fondo a ogni pagina: invito, Instagram e sito. */
    private function invitation(): void
    {
        $height = 9 * self::MM;
        $top = $this->h - 13 * self::MM - $height;
        $baseline = $top + $height / 2 + 3;
        $this->fill($this->theme->footerFill);
        $this->stroke($this->theme->line, 0.6);
        $this->roundedRect($this->lMargin, $top, $this->contentWidth(), $height, 8, 8, $this->theme->footerFill === null ? 'S' : 'F');
        $this->ink($this->theme->ink);
        $this->SetFont('Vera', 'B', 9);
        $this->Text($this->lMargin + 10, $baseline, 'Vuoi partecipare?');

        $handleWidth = $this->GetStringWidth(self::INSTAGRAM_HANDLE);
        $handleX = ($this->w - $handleWidth) / 2 + 7;
        $this->instagramIcon($handleX - 15, $baseline - 8.5, 10);
        $this->Text($handleX, $baseline, self::INSTAGRAM_HANDLE);
        $this->Link($handleX - 16, $top, $handleWidth + 16, $height, self::INSTAGRAM_URL);

        $siteWidth = $this->GetStringWidth(self::SITE_LABEL);
        $siteX = $this->w - $this->rMargin - 10 - $siteWidth;
        $this->Text($siteX, $baseline, self::SITE_LABEL);
        $this->Link($siteX, $top, $siteWidth, $height, self::SITE_URL);
    }

    private function instagramIcon(float $x, float $y, float $size): void
    {
        $this->stroke($this->theme->ink, $size * 0.1);
        $this->fill($this->theme->ink);
        $this->roundedRect($x, $y, $size, $size, $size * 0.28, $size * 0.28, 'S');
        $this->circle($x + $size / 2, $y + $size / 2, $size * 0.23, 'S');
        $this->circle($x + $size * 0.77, $y + $size * 0.23, $size * 0.05, 'B');
    }

    /** @param array{int, int, int} $color */
    public function ink(array $color): void
    {
        $this->SetTextColor(...$color);
    }

    /** @param array{int, int, int}|null $color */
    public function fill(?array $color): void
    {
        if ($color !== null) {
            $this->SetFillColor(...$color);
        }
    }

    /** @param array{int, int, int} $color */
    public function stroke(array $color, float $width): void
    {
        $this->SetDrawColor(...$color);
        $this->SetLineWidth($width);
    }

    private function circle(float $x, float $y, float $radius, string $style): void
    {
        $this->roundedRect($x - $radius, $y - $radius, 2 * $radius, 2 * $radius, $radius, $radius, $style);
    }

    /**
     * Rettangolo con raggio diverso per gli angoli alti e bassi (0 = retti).
     * Stile PDF: `S` bordo, `F` riempimento, `B` entrambi.
     */
    public function roundedRect(float $x, float $y, float $w, float $h, float $top, float $bottom, string $style): void
    {
        $point = fn (float $px, float $py): string => sprintf('%.2F %.2F', $px * $this->k, ($this->h - $py) * $this->k);
        // Distanza dei punti di controllo che approssima un quarto di cerchio.
        $t = $top * (1 - 0.5523);
        $b = $bottom * (1 - 0.5523);
        $r = $x + $w;
        $l = $y + $h;
        $path = $point($x + $top, $y) . ' m ' . $point($r - $top, $y) . ' l '
            . ($top > 0 ? $point($r - $t, $y) . ' ' . $point($r, $y + $t) . ' ' . $point($r, $y + $top) . ' c ' : '')
            . $point($r, $l - $bottom) . ' l '
            . ($bottom > 0 ? $point($r, $l - $b) . ' ' . $point($r - $b, $l) . ' ' . $point($r - $bottom, $l) . ' c ' : '')
            . $point($x + $bottom, $l) . ' l '
            . ($bottom > 0 ? $point($x + $b, $l) . ' ' . $point($x, $l - $b) . ' ' . $point($x, $l - $bottom) . ' c ' : '')
            . $point($x, $y + $top) . ' l '
            . ($top > 0 ? $point($x, $y + $t) . ' ' . $point($x + $t, $y) . ' ' . $point($x + $top, $y) . ' c ' : '');
        $this->_out($path . 'h ' . ($style === 'F' ? 'f' : $style));
    }

    public function left(): float
    {
        return $this->lMargin;
    }

    public function contentWidth(): float
    {
        return $this->w - $this->lMargin - $this->rMargin;
    }

    public function bottomLimit(): float
    {
        return $this->h - $this->bMargin;
    }

    public function bodyHeight(): float
    {
        return $this->h - $this->tMargin - $this->bMargin;
    }

    /**
     * Righe di un testo che va a capo nella larghezza data (parole intere,
     * parole troppo lunghe spezzate), rispettando gli a capo presenti.
     *
     * @return list<string>
     */
    public function wrap(string $text, float $width): array
    {
        $lines = [];
        foreach (preg_split('/\R/u', $text) ?: [''] as $paragraph) {
            $current = '';
            foreach (preg_split('/(\s+)/u', $paragraph, -1, PREG_SPLIT_NO_EMPTY) ?: [] as $word) {
                $candidate = $current === '' ? $word : $current . ' ' . $word;
                if ($this->GetStringWidth($candidate) <= $width) {
                    $current = $candidate;
                    continue;
                }
                if ($current !== '') {
                    $lines[] = $current;
                }
                $current = '';
                foreach (mb_str_split($word) as $char) {
                    if ($current !== '' && $this->GetStringWidth($current . $char) > $width) {
                        $lines[] = $current;
                        $current = '';
                    }
                    $current .= $char;
                }
            }
            $lines[] = $current;
        }

        return $lines;
    }
}
