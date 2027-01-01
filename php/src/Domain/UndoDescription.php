<?php

declare(strict_types=1);

namespace App\Domain;

/**
 * Dice in italiano che cosa annulla un passo di Undo, confrontando lo stato
 * attuale con quello salvato (services/undo_description.py).
 */
final class UndoDescription
{
    private const SONG_FIELDS = [
        'title' => 'titolo', 'tonality' => 'tonalità', 'public_notes' => 'note pubbliche',
        'admin_notes' => 'note admin', 'is_hidden' => 'visibilità',
    ];
    private const SLOT_FIELDS = ['display_name' => 'nome', 'admin_notes' => 'note', 'is_required' => 'obbligatorio/facoltativo'];

    /** @param list<string> $items */
    private static function join(array $items): string
    {
        return count($items) > 3
            ? implode(', ', array_slice($items, 0, 3)) . ' e altri ' . (count($items) - 3)
            : implode(', ', $items);
    }

    /**
     * @param array<string, list<array<string, mixed>>> $current
     * @param array<string, list<array<string, mixed>>> $previous
     * @param array<int, string> $musicians
     * @param list<array<string, mixed>> $addedSlots
     * @param list<array<string, mixed>> $keptSlots
     * @param list<array<string, mixed>> $removedApplications
     */
    public static function describe(string $action, array $current, array $previous, array $musicians, array $addedSlots, array $keptSlots, array $removedApplications): string
    {
        $songs = array_column($current['songs'], null, 'id');
        $slots = array_column($current['slots'], null, 'id');
        $before = array_column($previous['assignments'], null, 'instrument_slot_id');
        $after = array_column($current['assignments'], null, 'instrument_slot_id');
        $title = static fn (int $songId): string => "«{$songs[$songId]['title']}»";
        $place = static fn (int $slotId): string => "{$slots[$slotId]['display_name']} in {$title($slots[$slotId]['song_id'])}";
        $who = static fn (?array $assignment): ?string => $assignment === null ? null : $musicians[$assignment['musician_id']];

        $changed = array_values(array_filter(
            array_keys($slots),
            static fn (int $id): bool => $who($before[$id] ?? null) !== $who($after[$id] ?? null),
        ));
        $locks = array_values(array_filter(
            array_keys($slots),
            static fn (int $id): bool => isset($before[$id], $after[$id]) && $before[$id]['is_locked'] !== $after[$id]['is_locked'],
        ));

        if ($action === 'algorithm_run' || $action === 'resolve_ties') {
            $label = $action === 'algorithm_run' ? "esecuzione dell'algoritmo" : 'sorteggio dei pareggi';
            $count = count($changed) === 1 ? '1 assegnazione cambiata' : count($changed) . ' assegnazioni cambiate';

            return "$label ($count)";
        }
        if ($action === 'assignment_move' && $changed !== []) {
            return 'spostamento tra ' . self::join(array_map($place, $changed));
        }
        if (($action === 'assignment' || $action === 'unassign') && $changed !== []) {
            $slotId = $changed[0];
            $old = $who($before[$slotId] ?? null);
            $new = $who($after[$slotId] ?? null);
            if ($new === null) {
                return "rimozione di $old da {$place($slotId)}";
            }

            return $old === null
                ? "assegnazione di $new a {$place($slotId)}"
                : "sostituzione di $old con $new a {$place($slotId)}";
        }
        if ($action === 'assignment_lock' && $locks !== []) {
            $slotId = $locks[0];

            return ($after[$slotId]['is_locked'] ? 'blocco' : 'sblocco') . " di {$who($after[$slotId])} a {$place($slotId)}";
        }
        if ($action === 'lock_complete_songs') {
            return 'blocco delle assegnazioni dei brani completi (' . count($locks) . ')';
        }
        if ($action === 'application_create' && $removedApplications !== []) {
            $item = $removedApplications[0];

            return "candidatura di {$musicians[$item['musician_id']]} a {$place($item['instrument_slot_id'])}";
        }
        if ($action === 'slot_create' && $addedSlots !== []) {
            $text = 'aggiunta di ' . self::join(array_column($addedSlots, 'display_name')) . " in {$title($addedSlots[0]['song_id'])}";
            if ($keptSlots !== []) {
                $text .= '. Resta ' . self::join(array_column($keptSlots, 'display_name')) . ': qualcuno si è già candidato';
            }

            return $text;
        }
        if ($action === 'song_reorder') {
            return 'nuovo ordine dei brani';
        }
        if ($action === 'song_update' || $action === 'slot_update') {
            $isSong = $action === 'song_update';
            $now = $isSong ? $songs : $slots;
            foreach ($previous[$isSong ? 'songs' : 'slots'] ?? [] as $item) {
                $row = $now[$item['id']] ?? null;
                if ($row === null) {
                    continue;
                }
                $names = [];
                foreach ($isSong ? self::SONG_FIELDS : self::SLOT_FIELDS as $key => $name) {
                    if (($row[$key] ?? null) !== ($item[$key] ?? null)) {
                        $names[] = $name;
                    }
                }
                if ($names === []) {
                    continue;
                }
                $target = $isSong ? $title($item['id']) : $place($item['id']);
                if ($names === ['visibilità']) {
                    return $row['is_hidden'] ? "nascondi $target, ora è di nuovo visibile" : "mostra $target, ora è di nuovo nascosto";
                }

                return "modifica di $target (" . implode(', ', $names) . ')';
            }
        }

        return 'ultima operazione';
    }
}
