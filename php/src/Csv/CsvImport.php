<?php

declare(strict_types=1);

namespace App\Csv;

use App\Support\Py;

/** Lettura del CSV, proposte di correzione e riconoscimento delle opzioni (services/csv_import.py). */
final class CsvImport
{
    private const MOJIBAKE = ['Ã', 'Â', 'â€', 'â€™', 'â€œ'];

    /** Caratteri cp1252 fuori da Latin-1 → byte. */
    private const CP1252 = [
        0x20AC => 0x80, 0x201A => 0x82, 0x0192 => 0x83, 0x201E => 0x84, 0x2026 => 0x85, 0x2020 => 0x86, 0x2021 => 0x87,
        0x02C6 => 0x88, 0x2030 => 0x89, 0x0160 => 0x8A, 0x2039 => 0x8B, 0x0152 => 0x8C, 0x017D => 0x8E, 0x2018 => 0x91,
        0x2019 => 0x92, 0x201C => 0x93, 0x201D => 0x94, 0x2022 => 0x95, 0x2013 => 0x96, 0x2014 => 0x97, 0x02DC => 0x98,
        0x2122 => 0x99, 0x0161 => 0x9A, 0x203A => 0x9B, 0x0153 => 0x9C, 0x017E => 0x9E, 0x0178 => 0x9F,
    ];

    /**
     * @return array{headers: list<string>, records: list<array{row_number: int, start_line: int, end_line: int, cells: list<string>}>}
     */
    public static function parse(string $text): array
    {
        if ($text === '') {
            throw new CsvParseError('Il CSV è vuoto.', 1);
        }
        $reader = new CsvReader($text);
        try {
            $headers = $reader->next();
        } catch (\UnexpectedValueException $error) {
            throw new CsvParseError('Intestazione CSV non interpretabile: ' . $error->getMessage(), max($reader->lineNum, 1));
        }
        if ($headers === null) {
            throw new CsvParseError('Il CSV non contiene intestazioni.', 1);
        }
        $headers = array_map(Py::strip(...), $headers);
        if ($headers !== []) {
            $headers[0] = str_starts_with($headers[0], "\u{FEFF}") ? substr($headers[0], 3) : $headers[0];
        }
        if ($headers === [] || implode('', $headers) === '') {
            throw new CsvParseError('Il CSV non contiene intestazioni.', 1);
        }
        $records = [];
        $rowNumber = 2;
        while (true) {
            $startLine = $reader->lineNum + 1;
            try {
                $cells = $reader->next();
            } catch (\UnexpectedValueException $error) {
                throw new CsvParseError('Riga CSV non interpretabile: ' . $error->getMessage(), max($reader->lineNum, $startLine));
            }
            if ($cells === null) {
                break;
            }
            if ($cells === []) {
                $rowNumber++;
                continue;
            }
            $cells = array_map(Py::strip(...), $cells);
            if (count($cells) !== count($headers)) {
                throw new CsvParseError(sprintf('La riga %d contiene %d celle; ne sono attese %d.', $startLine, count($cells), count($headers)), $startLine);
            }
            $records[] = ['row_number' => $rowNumber, 'start_line' => $startLine, 'end_line' => $reader->lineNum, 'cells' => $cells];
            $rowNumber++;
        }

        return ['headers' => $headers, 'records' => $records];
    }

    private static function hasMarker(string $text): bool
    {
        foreach (self::MOJIBAKE as $marker) {
            if (str_contains($text, $marker)) {
                return true;
            }
        }

        return false;
    }

    /** text.encode(encoding) di Python; null se un carattere non è codificabile. */
    private static function encode(string $text, string $encoding): ?string
    {
        $bytes = '';
        foreach (mb_str_split($text) as $char) {
            $code = mb_ord($char, 'UTF-8');
            if ($code < 0x80 || ($code <= 0xFF && ($encoding === 'latin-1' || $code >= 0xA0))) {
                $bytes .= chr($code);
            } elseif ($encoding === 'cp1252' && isset(self::CP1252[$code])) {
                $bytes .= chr(self::CP1252[$code]);
            } else {
                return null;
            }
        }

        return $bytes;
    }

    /** Proposta di correzione del mojibake (IMP-12): originale → proposta. @return array{original: string, proposed: string}|null */
    public static function proposeRepair(string $text): ?array
    {
        if (!self::hasMarker($text)) {
            return null;
        }
        foreach (['cp1252', 'latin-1'] as $encoding) {
            $bytes = self::encode($text, $encoding);
            if ($bytes === null || !mb_check_encoding($bytes, 'UTF-8')) {
                continue;
            }
            if ($bytes !== $text && !self::hasMarker($bytes)) {
                return ['original' => $text, 'proposed' => $bytes];
            }
        }
        // IMP-12: proposta per le sequenze incomplete, senza applicarla ai dati.
        $repaired = (string) preg_replace('/Ã(?=' . '[\x{9}-\x{d}\x{1c}-\x{20}\x{85}\x{a0}\x{1680}\x{2000}-\x{200a}\x{2028}\x{2029}\x{202f}\x{205f}\x{3000}]' . '|$)/u', 'à', $text);
        if ($repaired !== $text) {
            return ['original' => $text, 'proposed' => $repaired];
        }

        return null;
    }

    /**
     * Opzioni del form riconosciute in una cella; il resto diventa commento.
     *
     * @param list<string> $knownOptions
     * @return array{matched: list<string>, comment: ?string}
     */
    public static function matchOptions(string $cell, array $knownOptions): array
    {
        $options = array_map(Py::strip(...), $knownOptions);
        foreach ($options as $option) {
            if ($option === '') {
                throw new \InvalidArgumentException('Le opzioni note non possono essere vuote.');
            }
        }
        $remaining = Py::strip($cell);
        // sorted(key=len, reverse=True) è stabile: a parità di lunghezza resta l'ordine.
        $indexed = array_map(null, $options, array_keys($options));
        usort($indexed, static fn (array $a, array $b): int => [mb_strlen($b[0]), $a[1]] <=> [mb_strlen($a[0]), $b[1]]);
        $ordered = array_column($indexed, 0);
        $matched = [];
        $comments = [];
        while ($remaining !== '') {
            $found = null;
            foreach ($ordered as $candidate) {
                if (str_starts_with($remaining, $candidate)
                    && (strlen($remaining) === strlen($candidate) || $remaining[strlen($candidate)] === ',')) {
                    $found = $candidate;
                    break;
                }
            }
            if ($found !== null) {
                $matched[] = $found;
                $remaining = Py::lstrip(substr($remaining, strlen($found)));
                if (str_starts_with($remaining, ',')) {
                    $remaining = Py::lstrip(substr($remaining, 1));
                }
                continue;
            }
            $separator = strpos($remaining, ', ');
            if ($separator === false) {
                $comments[] = $remaining;
                break;
            }
            $comments[] = Py::strip(substr($remaining, 0, $separator));
            $remaining = Py::lstrip(substr($remaining, $separator + 2));
        }
        $comment = implode(', ', array_filter($comments, static fn (string $part): bool => $part !== ''));

        return ['matched' => $matched, 'comment' => $comment === '' ? null : $comment];
    }
}
