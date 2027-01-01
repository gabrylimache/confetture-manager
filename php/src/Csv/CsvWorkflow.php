<?php

declare(strict_types=1);

namespace App\Csv;

use App\Support\Py;

/** Validazione del mapping e correzioni delle celle (services/csv_workflow.py). */
final class CsvWorkflow
{
    /** @return array{code: string, message: string, row_number: ?int, column_index: ?int, header: ?string} */
    public static function issue(string $code, string $message, ?int $row = null, ?int $column = null, ?string $header = null): array
    {
        return ['code' => $code, 'message' => $message, 'row_number' => $row, 'column_index' => $column, 'header' => $header];
    }

    /**
     * @param array{headers: list<string>, records: list<array<string, mixed>>} $document
     * @param list<array{column_index: int, role: ?string, header_text: string, song_id: ?int}> $columns
     * @param list<array{id: int, title: string, slot_options: list<array{0: int, 1: string}>}> $songs
     * @param array<string, true> $existingNames
     * @return array{issues: list<array<string, mixed>>, participants: list<array<string, mixed>>}
     */
    public static function validate(array $document, array $columns, array $songs, array $existingNames): array
    {
        $issues = [];
        $headers = $document['headers'];
        $headerCount = count($headers);
        $byIndex = [];
        foreach ($columns as $column) {
            $byIndex[$column['column_index']] = $column;
        }
        $songById = [];
        foreach ($songs as $song) {
            $songById[$song['id']] = $song;
        }
        $indexes = array_keys($byIndex);
        sort($indexes);
        if (count($columns) !== $headerCount || $indexes !== ($headerCount === 0 ? [] : range(0, $headerCount - 1))) {
            $issues[] = self::issue('invalid_mapping', 'Ogni colonna CSV deve avere un ruolo assegnato.');
        }
        foreach ($columns as $column) {
            if ($column['column_index'] >= $headerCount) {
                $issues[] = self::issue('invalid_mapping', 'La mappatura contiene una colonna non presente nel CSV.', null, $column['column_index']);
            }
        }
        $active = array_values(array_filter($columns, static fn (array $c): bool => $c['column_index'] < $headerCount && $c['role'] !== null));
        foreach ($columns as $column) {
            if ($column['role'] === null) {
                $issues[] = self::issue('missing_required_column', 'Assegnare un ruolo a ogni colonna CSV.');
                break;
            }
        }
        $ofRole = static fn (string $role): array => array_values(array_filter($active, static fn (array $c): bool => $c['role'] === $role));
        $nameColumns = $ofRole('name');
        if (count($nameColumns) !== 1) {
            $issues[] = self::issue('missing_required_column', 'Mappare esattamente una colonna come nome del musicista.');
        }
        foreach (['email', 'declared_instruments', 'general_comment'] as $role) {
            if (count($ofRole($role)) > 1) {
                $issues[] = self::issue('invalid_mapping', "È possibile mappare una sola colonna come '$role'.");
            }
        }
        $songColumns = $ofRole('song');
        $songIds = array_column($songColumns, 'song_id');
        if (count($songIds) !== count(array_unique($songIds))) {
            $issues[] = self::issue('invalid_mapping', 'Un brano può essere associato a una sola colonna CSV.');
        }
        foreach ($songColumns as $column) {
            if (!isset($songById[$column['song_id']])) {
                $issues[] = self::issue('unassociated_song_column', 'La colonna non è associata a un brano della Confettura.', null, $column['column_index'], $headers[$column['column_index']] ?? null);
            } elseif (Py::strip($column['header_text']) === '') {
                $issues[] = self::issue('invalid_mapping', 'Il testo della colonna-brano non può essere vuoto.', null, $column['column_index'], $headers[$column['column_index']]);
            }
        }
        if ($issues !== []) {
            return ['issues' => $issues, 'participants' => []];
        }

        $nameIndex = $nameColumns[0]['column_index'];
        $emailColumn = $ofRole('email')[0] ?? null;
        $instrumentsColumn = $ofRole('declared_instruments')[0] ?? null;
        $commentColumn = $ofRole('general_comment')[0] ?? null;
        $seen = [];
        $participants = [];
        foreach ($document['records'] as $record) {
            $cells = $record['cells'];
            $row = $record['row_number'];
            $fullName = $cells[$nameIndex];
            if ($fullName === '') {
                $issues[] = self::issue('missing_name', 'Il nome del musicista è vuoto.', $row, $nameIndex, $headers[$nameIndex]);
                continue;
            }
            if (isset($seen[$fullName])) {
                $issues[] = self::issue('duplicate_musician', "Musicista duplicato nel CSV: $fullName.", $row, $nameIndex, $headers[$nameIndex]);
                continue;
            }
            $seen[$fullName] = true;
            if (isset($existingNames[$fullName])) {
                $issues[] = self::issue('existing_musician', "Il musicista ha già un invio: $fullName.", $row, $nameIndex, $headers[$nameIndex]);
            }
            $applications = [];
            $comments = [];
            $rowSlots = [];
            foreach ($songColumns as $column) {
                $cell = $cells[$column['column_index']];
                if ($cell === '') {
                    continue;
                }
                $song = $songById[$column['song_id']];
                $match = CsvImport::matchOptions($cell, array_map(static fn (array $o): string => $o[1], $song['slot_options']));
                $slotsByLabel = [];
                foreach ($song['slot_options'] as [$slotId, $label]) {
                    $slotsByLabel[$label][] = $slotId;
                }
                foreach ($match['matched'] as $label) {
                    $slotId = $slotsByLabel[$label][0];
                    if (isset($rowSlots[$slotId])) {
                        $issues[] = self::issue('duplicate_application', "Candidatura duplicata per '$label' nel brano '{$song['title']}'.", $row, $column['column_index'], $headers[$column['column_index']]);
                        continue;
                    }
                    $rowSlots[$slotId] = true;
                    $applications[] = ['song_id' => $song['id'], 'slot_id' => $slotId];
                }
                if ($match['comment'] !== null) {
                    if ($match['matched'] === []) {
                        $issues[] = self::issue('unknown_instrument', "Strumento non presente nella struttura: '{$match['comment']}' (brano '{$song['title']}').", $row, $column['column_index'], $headers[$column['column_index']]);
                    } else {
                        $comments[] = ['song_id' => $song['id'], 'text' => $match['comment']];
                    }
                }
            }
            $email = $emailColumn !== null ? $cells[$emailColumn['column_index']] : '';
            $comment = $commentColumn !== null ? $cells[$commentColumn['column_index']] : '';
            $participants[] = [
                'row_number' => $row,
                'full_name' => $fullName,
                'email' => $email === '' ? null : $email,
                'declared_instruments_raw' => $instrumentsColumn !== null ? $cells[$instrumentsColumn['column_index']] : '',
                'general_comment' => $comment === '' ? null : $comment,
                'applications' => $applications,
                'comments' => $comments,
            ];
        }

        return ['issues' => $issues, 'participants' => $participants];
    }

    /**
     * @param array{headers: list<string>, records: list<array<string, mixed>>} $document
     * @param list<array{0: int, 1: int, 2: string}> $repairs
     */
    public static function applyRepairs(array $document, array $repairs): string
    {
        foreach ($repairs as [$row, $column, $accepted]) {
            if ($row < 2) {
                throw new \InvalidArgumentException('La correzione indica una riga non valida.');
            }
            if ($column < 0 || $column >= count($document['headers'])) {
                throw new \InvalidArgumentException('La correzione indica una colonna inesistente.');
            }
            $record = null;
            foreach ($document['records'] as $candidate) {
                if ($candidate['row_number'] === $row) {
                    $record = $candidate;
                    break;
                }
            }
            if ($record === null || $column >= count($record['cells'])) {
                throw new \InvalidArgumentException('La correzione indica una cella inesistente.');
            }
            $proposal = CsvImport::proposeRepair($record['cells'][$column]);
            if ($proposal === null || $proposal['proposed'] !== $accepted) {
                throw new \InvalidArgumentException('La correzione non corrisponde a una proposta valida.');
            }
        }

        return self::applyEdits($document, $repairs);
    }

    /**
     * @param array{headers: list<string>, records: list<array<string, mixed>>} $document
     * @param list<array{0: int, 1: int, 2: string}> $edits
     */
    public static function applyEdits(array $document, array $edits): string
    {
        $rows = [$document['headers']];
        $rowIndexes = [];
        foreach ($document['records'] as $index => $record) {
            $rows[] = $record['cells'];
            $rowIndexes[$record['row_number']] = $index + 1;
        }
        foreach ($edits as [$row, $column, $value]) {
            if ($column < 0 || $column >= count($document['headers'])) {
                throw new \InvalidArgumentException('La correzione indica una colonna inesistente.');
            }
            $rowIndex = $row === 1 ? 0 : ($rowIndexes[$row] ?? null);
            if ($rowIndex === null) {
                throw new \InvalidArgumentException('La correzione indica una riga inesistente.');
            }
            if ($rowIndex > 0 && $column >= count($document['records'][$rowIndex - 1]['cells'])) {
                throw new \InvalidArgumentException('La correzione indica una cella inesistente.');
            }
            $rows[$rowIndex][$column] = Py::strip($value);
        }

        return CsvReader::write($rows);
    }
}
