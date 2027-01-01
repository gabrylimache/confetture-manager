<?php

declare(strict_types=1);

namespace App\Domain;

use App\Http\HttpError;
use App\Support\Db;

/**
 * PDF della scaletta generati solo dagli snapshot pubblicati (services/pdf.py):
 * generale o personale di un musicista.
 */
final class Pdf
{
    /** Larghezza delle colonne strumento, musicista e stato. */
    private const COLUMNS = [0.37, 0.42, 0.21];
    /** Interlinea rispetto al corpo del testo. */
    private const LEADING = 1.25;
    /** Oltre queste righe le note vanno sotto l'intestazione, che non si divide tra due pagine. */
    private const MAX_HEADER_NOTE_LINES = 12;

    public function __construct(private readonly Db $db)
    {
    }

    /**
     * PDF dell'ultimo snapshot della Confettura.
     *
     * @return array{0: string, 1: string} contenuto e nome del file
     */
    public function latest(int $confetturaId, ?int $musicianId = null, string $style = 'bw'): array
    {
        if ($this->db->value('SELECT id FROM confetture WHERE id = ?', [$confetturaId]) === null) {
            throw new HttpError(404, 'Confettura non trovata.');
        }
        $snapshot = (new Publishing($this->db))->latest($confetturaId);
        if ($snapshot === null) {
            throw new HttpError(404, 'Non esiste ancora uno snapshot da esportare in PDF.');
        }
        if (!in_array($snapshot['kind'], ['provisional', 'official'], true)) {
            throw new HttpError(409, 'Tipo di snapshot non valido nel database.');
        }
        $content = Publishing::decodeContent($snapshot['snapshot_json']);
        $musicianName = null;
        if ($musicianId !== null) {
            $musicianName = $this->db->value(
                'SELECT full_name FROM musicians WHERE id = ? AND confettura_id = ?',
                [$musicianId, $confetturaId],
            );
            if ($musicianName === null) {
                throw new HttpError(404, 'Musicista non trovato in questa Confettura.');
            }
        }

        return self::build($snapshot, $content, $musicianId, $musicianName, $style);
    }

    /**
     * @param array<string, mixed> $snapshot riga di published_snapshots
     * @param array<string, mixed> $content contenuto decodificato
     * @return array{0: string, 1: string}
     */
    public static function build(array $snapshot, array $content, ?int $musicianId, ?string $selectedName = null, string $style = 'bw'): array
    {
        $label = $snapshot['kind'] === 'provisional' ? 'Provvisoria' : 'Ufficiale';
        $published = new \DateTimeImmutable($snapshot['published_at'], new \DateTimeZone('UTC'));
        $publishedLabel = $published->format('d/m/Y H:i') . ' UTC';
        $eventDate = \DateTimeImmutable::createFromFormat('!Y-m-d', $content['event_date'])->format('d/m/Y');

        $personal = $musicianId === null ? null : self::songsForMusician($content, $musicianId);
        $personalSlots = [];
        foreach ($personal ?? [] as [, $slots]) {
            array_push($personalSlots, ...$slots);
        }
        $musicianName = $selectedName ?? ($personalSlots[0]['assignee'] ?? null);

        if ($musicianId !== null && $musicianName === null) {
            throw new HttpError(404, 'Il musicista non ha assegnazioni in questo snapshot.');
        }

        $pdf = new PdfDocument(PdfTheme::get($style));
        $pdf->SetTitle("Scaletta $label - {$content['confettura_name']}", true);
        $pdf->headerName = self::printable($content['confettura_name']);
        $pdf->headerDate = $eventDate;
        $pdf->footerPublished = $publishedLabel;
        $pdf->AddPage();
        self::banner($pdf, $label, $content['confettura_name'], $eventDate, $musicianName);

        $songs = $personal ?? array_map(static fn (array $song): array => [$song, $song['slots']], $content['songs']);
        foreach ($songs as [$song, $slots]) {
            self::song($pdf, $song, $slots);
        }
        if ($songs === []) {
            $text = $musicianId !== null
                ? 'Nessuna assegnazione per questo musicista nello snapshot.'
                : 'Lo snapshot non contiene brani visibili.';
            $pdf->SetFont('Vera', '', 10);
            self::flow($pdf, $pdf->wrap($text, $pdf->contentWidth()), 10);
        }

        return [$pdf->Output('S'), self::filename($snapshot['kind'], $content['confettura_name'], $musicianName, $style)];
    }

    public static function filename(string $kind, string $confetturaName, ?string $musicianName, string $style = 'bw'): string
    {
        $parts = ['Scaletta', $kind === 'provisional' ? 'Provvisoria' : 'Ufficiale', 'Confetture', self::safePart($confetturaName)];
        if ($musicianName !== null) {
            $parts[] = self::safePart($musicianName);
        }
        if ($style === 'color') {
            $parts[] = 'Colori';
        }

        return implode('_', $parts) . '.pdf';
    }

    public static function safePart(string $value): string
    {
        $safe = rtrim(trim((string) preg_replace('/[<>:"\/\\\\|?*\x00-\x1f]+/u', '_', $value)), '. ');

        return $safe === '' ? 'Confettura' : $safe;
    }

    /** Intestazione Content-Disposition con nome ASCII e nome UTF-8 (RFC 5987). */
    public static function contentDisposition(string $filename): string
    {
        $ascii = str_replace(['?', '"'], '_', (string) preg_replace('/[^\x00-\x7F]/u', '?', $filename));
        $encoded = str_replace('%2F', '/', rawurlencode($filename));

        return "attachment; filename=\"$ascii\"; filename*=UTF-8''$encoded";
    }

    public static function abbreviate(string $name): string
    {
        $tokens = preg_split('/\s+/u', trim($name), -1, PREG_SPLIT_NO_EMPTY) ?: [];
        if (count($tokens) < 2) {
            return $name;
        }

        return mb_substr($tokens[0], 0, 1) . '. ' . implode(' ', array_slice($tokens, 1));
    }

    /** @param array<string, mixed> $slot */
    public static function fitName(PdfDocument $pdf, array $slot, float $width): ?string
    {
        $name = $slot['assignee'];
        if ($name === null) {
            return null;
        }
        $pdf->SetFont('Vera', '', 9);
        if ($pdf->GetStringWidth($name) <= $width) {
            return $name;
        }

        return $slot['assignee_short_name'] ?: self::abbreviate($name);
    }

    /**
     * @param array<string, mixed> $content
     * @return list<array{0: array<string, mixed>, 1: list<array<string, mixed>>}>
     */
    public static function songsForMusician(array $content, int $musicianId): array
    {
        $selected = [];
        foreach ($content['songs'] as $song) {
            $slots = array_values(array_filter(
                $song['slots'],
                static fn (array $slot): bool => $slot['assignee_id'] === $musicianId && in_array($slot['state'], ['locked', 'tentative'], true),
            ));
            if ($slots !== []) {
                $selected[] = [$song, $slots];
            }
        }

        return $selected;
    }

    /** Il font non ha questi simboli: senza sostituzione uscirebbe un quadratino. */
    private static function printable(string $value): string
    {
        return str_replace(['♯', '♭', '→'], ['#', 'b', '->'], $value);
    }

    /**
     * Scrive righe già divise a partire da $y, senza cambiare pagina.
     *
     * @param list<string> $lines
     */
    private static function text(PdfDocument $pdf, array $lines, float $x, float $y, float $width, float $size, string $align = 'L'): void
    {
        foreach ($lines as $line) {
            $pdf->SetXY($x, $y);
            $pdf->Cell($width, $size * self::LEADING, $line, 0, 0, $align);
            $y += $size * self::LEADING;
        }
    }

    /**
     * Testo normale che continua sulla pagina dopo quando serve.
     *
     * @param list<string> $lines
     */
    private static function flow(PdfDocument $pdf, array $lines, float $size): void
    {
        $leading = $size * self::LEADING;
        foreach ($lines as $line) {
            if ($pdf->GetY() + $leading > $pdf->bottomLimit()) {
                $pdf->AddPage();
            }
            $y = $pdf->GetY();
            self::text($pdf, [$line], $pdf->left(), $y, $pdf->contentWidth(), $size);
            $pdf->SetY($y + $leading);
        }
    }

    private static function banner(PdfDocument $pdf, string $label, string $name, string $date, ?string $musicianName): void
    {
        $theme = $pdf->theme;
        $left = $pdf->left();
        $width = $pdf->contentWidth();
        $padding = $theme->bannerFill === null ? 0.0 : 14.0;
        $logoWidth = $theme->showLogo ? 34 * PdfDocument::MM : 0.0;
        $logoHeight = $logoWidth * 192 / 243;
        $textX = $left + $padding + ($theme->showLogo ? $logoWidth + 22 : 0);
        $textWidth = $left + $width - $textX - 6;

        $pdf->SetFont('Vera', 'B', 20);
        $nameLines = $pdf->wrap(self::printable($name), $textWidth);
        $prefix = 'I brani di ';
        $pdf->SetFont('Vera', '', 11);
        $prefixWidth = $pdf->GetStringWidth($prefix);
        $pdf->SetFont('Vera', 'B', 11);
        $musicianLines = $musicianName === null ? [] : $pdf->wrap(self::printable($musicianName), $textWidth - $prefixWidth);

        $line = self::LEADING;
        $textHeight = 8.5 * $line + count($nameLines) * 20 * $line + 2 + 11 * $line
            + ($musicianLines === [] ? 0 : 3 + count($musicianLines) * 11 * $line);
        $height = max($textHeight, $logoHeight) + 22;
        $top = $pdf->GetY();
        if ($theme->bannerFill !== null) {
            $pdf->fill($theme->bannerFill);
            $pdf->roundedRect($left, $top, $width, $height, 12, 12, 'F');
        } else {
            $pdf->stroke($theme->ink, 1.2);
            $pdf->Line($left, $top + $height, $left + $width, $top + $height);
        }
        if ($theme->showLogo) {
            $pdf->Image(PdfDocument::LOGO, $left + $padding, $top + ($height - $logoHeight) / 2, $logoWidth, $logoHeight);
        }

        $y = $top + 10 + ($height - 22 - $textHeight) / 2;
        $pdf->ink($theme->bannerAccent);
        $pdf->SetFont('Vera', 'B', 8.5);
        self::text($pdf, ['SCALETTA ' . mb_strtoupper($label)], $textX, $y, $textWidth, 8.5);
        $y += 8.5 * $line;
        $pdf->ink($theme->ink);
        $pdf->SetFont('Vera', 'B', 20);
        self::text($pdf, $nameLines, $textX, $y, $textWidth, 20);
        $y += count($nameLines) * 20 * $line + 2;
        $pdf->SetFont('Vera', '', 11);
        self::text($pdf, [$date], $textX, $y, $textWidth, 11);
        if ($musicianLines !== []) {
            $y += 11 * $line + 3;
            self::text($pdf, [$prefix], $textX, $y, $prefixWidth, 11);
            $pdf->SetFont('Vera', 'B', 11);
            self::text($pdf, $musicianLines, $textX + $prefixWidth, $y, $textWidth - $prefixWidth, 11);
        }
        $pdf->SetY($top + $height + 5 * PdfDocument::MM);
    }

    /**
     * Un brano: intestazione con la tonalità in evidenza e tabella degli slot.
     * Va su una pagina nuova se non sta nello spazio rimasto.
     *
     * @param array<string, mixed> $song
     * @param list<array<string, mixed>> $slots
     */
    private static function song(PdfDocument $pdf, array $song, array $slots): void
    {
        $header = self::songHeader($pdf, $song);
        $rows = self::slotRows($pdf, $slots);
        $notesHeight = count($header['longNotes']) * 8.5 * self::LEADING;
        $total = $header['height'] + $notesHeight + array_sum(array_column($rows, 'height'));
        // Se il brano è più lungo di una pagina, almeno l'intestazione non resta sola.
        $minimum = $header['height'] + ($header['longNotes'] === [] ? $rows[0]['height'] + ($rows[1]['height'] ?? 0) : 8.5 * self::LEADING);
        $needed = $total <= $pdf->bodyHeight() ? $total : $minimum;
        if ($pdf->GetY() + $needed > $pdf->bottomLimit()) {
            $pdf->AddPage();
        }
        self::drawSongHeader($pdf, $header);
        if ($header['longNotes'] !== []) {
            $pdf->ink($pdf->theme->ink);
            $pdf->SetFont('Vera', '', 8.5);
            self::flow($pdf, $header['longNotes'], 8.5);
        }
        self::drawRows($pdf, $rows);
        $pdf->SetY($pdf->GetY() + 4 * PdfDocument::MM);
    }

    /**
     * @param array<string, mixed> $song
     * @return array{title: list<string>, notes: list<string>, longNotes: list<string>, tonality: list<string>, size: float, labelWidth: float, boxWidth: float, boxHeight: float, height: float}
     */
    private static function songHeader(PdfDocument $pdf, array $song): array
    {
        // Tonalità in una pillola propria: si trova al volo senza coprire il titolo.
        $tonality = self::printable(trim((string) $song['tonality']));
        $size = 11.0;
        $tonalityLines = [];
        $labelWidth = $boxWidth = $boxHeight = 0.0;
        if ($tonality !== '') {
            $pdf->SetFont('Vera', '', 7);
            $labelWidth = $pdf->GetStringWidth('Tonalità') + 5;
            $available = 62 * PdfDocument::MM - 18 - $labelWidth;
            $pdf->SetFont('Vera', 'B', $size);
            if ($pdf->GetStringWidth($tonality) > $available) {
                $size = 9.0;
                $pdf->SetFont('Vera', 'B', $size);
            }
            $tonalityLines = $pdf->wrap($tonality, $available);
            $boxWidth = 18 + $labelWidth + max(array_map($pdf->GetStringWidth(...), $tonalityLines));
            $boxHeight = count($tonalityLines) * $size * self::LEADING + 6;
        }

        $textWidth = $pdf->contentWidth() - 15 - ($boxWidth > 0 ? $boxWidth + 12 : 0);
        $pdf->SetFont('Vera', 'B', 13);
        $title = $pdf->wrap(($song['position'] + 1) . '. ' . self::printable($song['title']), $textWidth);
        $notes = $longNotes = [];
        if (trim((string) $song['public_notes']) !== '') {
            $pdf->SetFont('Vera', '', 8.5);
            $text = self::printable($song['public_notes']);
            $notes = $pdf->wrap($text, $textWidth);
            if (count($notes) > self::MAX_HEADER_NOTE_LINES) {
                $longNotes = $pdf->wrap($text, $pdf->contentWidth());
                $notes = [];
            }
        }
        $textHeight = count($title) * 13 * self::LEADING + ($notes === [] ? 0 : 2 + count($notes) * 8.5 * self::LEADING);

        return [
            'title' => $title, 'notes' => $notes, 'longNotes' => $longNotes, 'tonality' => $tonalityLines, 'size' => $size,
            'labelWidth' => $labelWidth, 'boxWidth' => $boxWidth, 'boxHeight' => $boxHeight, 'height' => max($textHeight, $boxHeight) + 12,
        ];
    }

    /** @param array{title: list<string>, notes: list<string>, longNotes: list<string>, tonality: list<string>, size: float, labelWidth: float, boxWidth: float, boxHeight: float, height: float} $header */
    private static function drawSongHeader(PdfDocument $pdf, array $header): void
    {
        $theme = $pdf->theme;
        $left = $pdf->left();
        $top = $pdf->GetY();
        $width = $pdf->contentWidth();
        $line = self::LEADING;
        $pdf->fill($theme->songFill);
        $pdf->stroke($theme->line, 0.8);
        $pdf->roundedRect($left, $top, $width, $header['height'], 8, 0, $theme->songFill === null ? 'S' : 'B');

        $titleHeight = count($header['title']) * 13 * $line;
        $textHeight = $titleHeight + ($header['notes'] === [] ? 0 : 2 + count($header['notes']) * 8.5 * $line);
        $y = $top + ($header['height'] - $textHeight) / 2;
        $pdf->ink($theme->ink);
        $pdf->SetFont('Vera', 'B', 13);
        self::text($pdf, $header['title'], $left + 9, $y, $width, 13);
        $pdf->SetFont('Vera', '', 8.5);
        self::text($pdf, $header['notes'], $left + 9, $y + $titleHeight + 2, $width, 8.5);

        if ($header['tonality'] !== []) {
            $x = $left + $width - 6 - $header['boxWidth'];
            $y = $top + ($header['height'] - $header['boxHeight']) / 2;
            $pdf->fill($theme->tonalityFill);
            $pdf->stroke($theme->ink, 0.9);
            $pdf->roundedRect($x, $y, $header['boxWidth'], $header['boxHeight'], 9, 9, $theme->tonalityFill === null ? 'S' : 'F');
            $pdf->ink($theme->tonalityInk);
            $pdf->SetFont('Vera', '', 7);
            // Stessa linea di base della prima riga del valore.
            self::text($pdf, ['Tonalità'], $x + 9, $y + 3 + ($header['size'] - 7) * (self::LEADING / 2 + 0.3), $header['labelWidth'], 7);
            $pdf->SetFont('Vera', 'B', $header['size']);
            self::text($pdf, $header['tonality'], $x + 9 + $header['labelWidth'], $y + 3, $header['boxWidth'], $header['size']);
        }
        $pdf->SetY($top + $header['height']);
    }

    /**
     * Righe della tabella; la prima è l'intestazione delle colonne.
     *
     * @param list<array<string, mixed>> $slots
     * @return list<array{cells: list<array{lines: list<string>, style: string, size: float, muted: bool}>, height: float}>
     */
    private static function slotRows(PdfDocument $pdf, array $slots): array
    {
        $rows = [self::row($pdf, [['STRUMENTO', 'B', 7.0, true], ['MUSICISTA', 'B', 7.0, true], ['STATO', 'B', 7.0, true]])];
        foreach ($slots as $slot) {
            $name = self::fitName($pdf, $slot, self::COLUMNS[1] * $pdf->contentWidth() - 18);
            $tentative = $slot['state'] === 'tentative' && $name !== null;
            $state = $tentative ? 'Provvisorio *' : ($slot['state'] === 'locked' ? 'Bloccato' : 'Da assegnare');
            $rows[] = self::row($pdf, [
                [$slot['name'], '', 9.5, false],
                [$name === null ? '—' : ($tentative ? $name . '*' : $name), $name === null ? '' : ($tentative ? 'I' : 'B'), 9.5, false],
                [$state, '', 8.0, true],
            ]);
        }

        return $rows;
    }

    /**
     * @param list<array{0: string, 1: string, 2: float, 3: bool}> $cells testo, stile, corpo, grigio
     * @return array{cells: list<array{lines: list<string>, style: string, size: float, muted: bool}>, height: float}
     */
    private static function row(PdfDocument $pdf, array $cells): array
    {
        $result = [];
        $height = 0.0;
        foreach ($cells as $index => [$text, $style, $size, $muted]) {
            $pdf->SetFont('Vera', $style, $size);
            $lines = $pdf->wrap(self::printable($text), self::COLUMNS[$index] * $pdf->contentWidth() - 15);
            $height = max($height, count($lines) * $size * self::LEADING);
            $result[] = ['lines' => $lines, 'style' => $style, 'size' => $size, 'muted' => $muted];
        }

        return ['cells' => $result, 'height' => $height + 7];
    }

    /** @param list<array{cells: list<array{lines: list<string>, style: string, size: float, muted: bool}>, height: float}> $rows */
    private static function drawRows(PdfDocument $pdf, array $rows): void
    {
        $pending = array_slice($rows, 1);
        do {
            // Su ogni pagina: intestazione delle colonne e le righe che ci stanno.
            $page = [$rows[0]];
            $height = $rows[0]['height'];
            if ($pdf->GetY() + $height + ($pending[0]['height'] ?? 0) > $pdf->bottomLimit()) {
                $pdf->AddPage();
            }
            while ($pending !== [] && (count($page) === 1 || $pdf->GetY() + $height + $pending[0]['height'] <= $pdf->bottomLimit())) {
                $row = array_shift($pending);
                $page[] = $row;
                $height += $row['height'];
            }
            self::drawTable($pdf, $page, $height, $pending === []);
        } while ($pending !== []);
    }

    /** @param list<array{cells: list<array{lines: list<string>, style: string, size: float, muted: bool}>, height: float}> $rows */
    private static function drawTable(PdfDocument $pdf, array $rows, float $height, bool $last): void
    {
        $theme = $pdf->theme;
        $left = $pdf->left();
        $width = $pdf->contentWidth();
        $y = $pdf->GetY();
        $pdf->stroke($theme->line, 0.8);
        $pdf->roundedRect($left, $y, $width, $height, 0, $last ? 8 : 0, 'S');
        $pdf->stroke($theme->line, 0.4);
        foreach ($rows as $index => $row) {
            if ($index > 0) {
                $pdf->Line($left, $y, $left + $width, $y);
            }
            $x = $left;
            foreach ($row['cells'] as $column => $cell) {
                $pdf->ink($cell['muted'] ? $theme->muted : $theme->ink);
                $pdf->SetFont('Vera', $cell['style'], $cell['size']);
                $textHeight = count($cell['lines']) * $cell['size'] * self::LEADING;
                self::text($pdf, $cell['lines'], $x + 9, $y + 3 + ($row['height'] - 7 - $textHeight) / 2, self::COLUMNS[$column] * $width, $cell['size']);
                $x += self::COLUMNS[$column] * $width;
            }
            $y += $row['height'];
        }
        $pdf->SetY($y);
    }
}
