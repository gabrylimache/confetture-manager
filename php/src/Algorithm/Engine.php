<?php

declare(strict_types=1);

namespace App\Algorithm;

/**
 * Algoritmo di assegnazione puro e deterministico, fasi 0–4
 * (docs/01-algoritmo.md; porting di services/algorithm/engine.py e ranking.py).
 *
 * Tutti gli identificativi sono stringhe, come nel Python: anche gli spareggi
 * sugli id (max di tuple, min nel sorteggio) confrontano stringhe.
 *
 * Formato dei dati in ingresso (vedi AlgorithmData::load):
 *   songs: list<{song_id, active, position, slots: list<slot>}>
 *   slot: {slot_id, song_id, family, is_vocal, required, position,
 *          candidates: list<string>, blocked_assignment: ?string}
 *   musicians: array<string, {musician_id, preferred_song_ids, favorite_song_ids,
 *          max_songs: ?int, previous_load: int, is_organizer: bool}>
 *   existing_assignments: list<{slot_id, musician_id, locked}>
 *
 * Risultato: {assignments: list<[slot_id, musician_id]>, slots_to_decide:
 * list<{slot_id, kind, candidates}>, critical: list<{musician_id, kind,
 * options: list<{slot_id, assigned_musician_id, locked}>}>, changed_count,
 * resolved_ties_count, reasons: array<slot_id, string>}
 */
final class Engine
{
    /**
     * @param array<string, mixed> $data
     * @return array<string, mixed>
     */
    public static function run(array $data, int $floor = 3): array
    {
        if ($floor < 0) {
            throw new \InvalidArgumentException('floor non può essere negativo');
        }
        $songs = array_values(array_filter($data['songs'], static fn (array $song): bool => $song['active']));
        $musicians = $data['musicians'];
        $activeSlots = [];
        foreach ($songs as $song) {
            foreach ($song['slots'] as $slot) {
                $activeSlots[$slot['slot_id']] = $slot;
            }
        }
        $locked = new Map();
        $previous = new Map();
        foreach ($data['existing_assignments'] as $assignment) {
            if (!isset($activeSlots[$assignment['slot_id']])) {
                continue;
            }
            $previous->set($assignment['slot_id'], $assignment['musician_id']);
            if ($assignment['locked']) {
                $locked->set($assignment['slot_id'], $assignment['musician_id']);
            }
        }
        foreach ($activeSlots as $slot) {
            if ($slot['blocked_assignment'] !== null) {
                $current = $locked->get($slot['slot_id']);
                if ($current !== null && $current !== $slot['blocked_assignment']) {
                    throw new \UnexpectedValueException("Assegnazioni bloccate in conflitto per {$slot['slot_id']}");
                }
                $old = $previous->get($slot['slot_id']);
                if ($old !== null && $old !== $slot['blocked_assignment']) {
                    throw new \UnexpectedValueException("Assegnazioni in conflitto per {$slot['slot_id']}");
                }
                $locked->set($slot['slot_id'], $slot['blocked_assignment']);
            }
        }

        $lockedIds = array_flip($locked->keys());
        $orderedSongs = self::sortStable($songs, static fn (array $a, array $b): int => [self::songClass($a, $lockedIds), $a['position']] <=> [self::songClass($b, $lockedIds), $b['position']]);
        $orderedSlots = [];
        foreach ($orderedSongs as $song) {
            array_push($orderedSlots, ...self::slotsInOrder($song));
        }
        $slotsById = [];
        foreach ($orderedSlots as $slot) {
            $slotsById[$slot['slot_id']] = $slot;
        }

        foreach ($orderedSlots as $slot) {
            foreach ($slot['candidates'] as $musicianId) {
                if (!isset($musicians[$musicianId])) {
                    throw new \UnexpectedValueException("Musicista candidato sconosciuto: $musicianId");
                }
            }
        }
        foreach ($locked->pairs() as [$slotId, $musicianId]) {
            if (!isset($musicians[$musicianId])) {
                throw new \UnexpectedValueException("Musicista assegnato sconosciuto: $musicianId");
            }
            if (!isset($slotsById[$slotId])) {
                throw new \UnexpectedValueException("Slot bloccato sconosciuto: $slotId");
            }
        }

        $assignments = clone $locked;
        $reasons = [];
        $doubleRole = new Map();

        // Fase 1: assegna i candidati unici, iterando dopo ogni aggiornamento.
        while (true) {
            $singletons = [];
            foreach ($orderedSlots as $slot) {
                if ($assignments->has($slot['slot_id']) || $doubleRole->has($slot['slot_id'])) {
                    continue;
                }
                $eligible = self::eligible($slot, $musicians, $assignments, $slotsById);
                if (count($eligible) === 1) {
                    $singletons[] = [$slot, $eligible[0]];
                }
            }
            $uniqueNonvocal = new Map();
            foreach ($singletons as [$slot, $musicianId]) {
                if (!$slot['is_vocal']) {
                    $key = $slot['song_id'] . "\0" . $musicianId;
                    $uniqueNonvocal->set($key, [...($uniqueNonvocal->get($key) ?? []), $slot['slot_id']]);
                }
            }
            foreach ($uniqueNonvocal->pairs() as [$key, $slotIds]) {
                if (count($slotIds) >= 2) {
                    $musicianId = explode("\0", $key, 2)[1];
                    foreach ($slotIds as $slotId) {
                        $doubleRole->set($slotId, [$musicianId]);
                    }
                }
            }
            $new = array_values(array_filter($singletons, static fn (array $pair): bool => !$doubleRole->has($pair[0]['slot_id'])));
            if ($new === []) {
                break;
            }
            foreach ($new as [$slot, $musicianId]) {
                $assignments->set($slot['slot_id'], $musicianId);
                $reasons[$slot['slot_id']] = 'Unico candidato disponibile.';
            }
        }

        // Fase 2: risolve i contesi, rinviando i pareggi finché il carico può cambiare.
        $pending = array_values(array_filter(
            $orderedSlots,
            static fn (array $slot): bool => !$assignments->has($slot['slot_id'])
                && !$doubleRole->has($slot['slot_id'])
                && count(self::eligible($slot, $musicians, $assignments, $slotsById)) >= 2,
        ));
        while (true) {
            $progress = false;
            foreach ($pending as $slot) {
                $eligible = self::eligible($slot, $musicians, $assignments, $slotsById);
                if ($eligible === []) {
                    continue;
                }
                if (count($eligible) === 1) {
                    $assignments->set($slot['slot_id'], $eligible[0]);
                    $reasons[$slot['slot_id']] = 'Unico candidato ancora disponibile.';
                    $progress = true;
                    continue;
                }
                [$loads, $apps, $alternatives] = self::metrics($songs, $musicians, $assignments, $slotsById, $slot['song_id']);
                $best = Ranking::top($eligible, $musicians, $slot['song_id'], $loads, $apps, $alternatives, $floor);
                if (count($best) === 1) {
                    $assignments->set($slot['slot_id'], $best[0]);
                    $reasons[$slot['slot_id']] = Ranking::reason($best[0], $eligible, $musicians, $slot['song_id'], $loads, $apps, $alternatives, $floor);
                    $progress = true;
                }
            }
            if (!$progress) {
                break;
            }
        }

        // Fase 3: segnala solo i musicisti non organizzatori senza brani (ALG-9).
        [$loads, $apps] = self::metrics($songs, $musicians, $assignments, $slotsById, null);
        $critical = [];
        foreach ($musicians as $musicianId => $musician) {
            $musicianId = (string) $musicianId;
            if ($musician['is_organizer'] || $apps[$musicianId] === 0 || $loads[$musicianId] !== 0) {
                continue;
            }
            $options = [];
            foreach ($orderedSlots as $slot) {
                if (in_array($musicianId, $slot['candidates'], true)) {
                    $options[] = [
                        'slot_id' => $slot['slot_id'],
                        'assigned_musician_id' => $assignments->get($slot['slot_id']),
                        'locked' => $locked->has($slot['slot_id']),
                    ];
                }
            }
            $critical[] = ['musician_id' => $musicianId, 'kind' => 'NO_SONGS', 'options' => $options];
        }

        // Fase 4: costruisce le decisioni nell'ordine esplicito degli slot.
        $decisions = new Map();
        foreach ($doubleRole->pairs() as [$slotId, $candidates]) {
            $decisions->set($slotId, ['slot_id' => $slotId, 'kind' => 'DOUBLE_ROLE', 'candidates' => $candidates]);
        }
        foreach ($pending as $slot) {
            if ($assignments->has($slot['slot_id'])) {
                continue;
            }
            $eligible = self::eligible($slot, $musicians, $assignments, $slotsById);
            if (count($eligible) < 2) {
                continue;
            }
            [$loads, $apps, $alternatives] = self::metrics($songs, $musicians, $assignments, $slotsById, $slot['song_id']);
            $best = Ranking::top($eligible, $musicians, $slot['song_id'], $loads, $apps, $alternatives, $floor);
            if (count($best) >= 2) {
                $decisions->set($slot['slot_id'], ['slot_id' => $slot['slot_id'], 'kind' => 'TIE', 'candidates' => $best]);
            }
        }
        $orderedDecisions = [];
        foreach ($orderedSlots as $slot) {
            if ($decisions->has($slot['slot_id'])) {
                $orderedDecisions[] = $decisions->get($slot['slot_id']);
            }
        }

        $proposals = [];
        $changed = 0;
        foreach ($orderedSlots as $slot) {
            $slotId = $slot['slot_id'];
            if ($assignments->has($slotId) && !$locked->has($slotId)) {
                $proposals[] = [$slotId, $assignments->get($slotId)];
            }
            if (!$locked->has($slotId) && $previous->get($slotId) !== $assignments->get($slotId)) {
                $changed++;
            }
        }
        $proposalReasons = [];
        foreach ($proposals as [$slotId]) {
            if (isset($reasons[$slotId])) {
                $proposalReasons[$slotId] = $reasons[$slotId];
            }
        }

        return [
            'assignments' => $proposals,
            'slots_to_decide' => $orderedDecisions,
            'critical' => $critical,
            'changed_count' => $changed,
            'resolved_ties_count' => 0,
            'reasons' => $proposalReasons,
        ];
    }

    /**
     * Risolve su richiesta i pareggi con un sorteggio a seme fisso e rilancia le fasi (D-03).
     *
     * @param array<string, mixed> $data
     * @return array<string, mixed>
     */
    public static function resolveTies(array $data, string $seed, int $floor = 3): array
    {
        $lockedAssignments = [];
        foreach ($data['existing_assignments'] as $assignment) {
            if ($assignment['locked']) {
                $lockedAssignments[] = ['slot_id' => $assignment['slot_id'], 'musician_id' => $assignment['musician_id'], 'locked' => true];
            }
        }
        $activeSlots = [];
        foreach ($data['songs'] as $song) {
            if ($song['active']) {
                array_push($activeSlots, ...$song['slots']);
            }
        }
        $activeIds = array_flip(array_column($activeSlots, 'slot_id'));
        $previous = new Map();
        foreach ($data['existing_assignments'] as $assignment) {
            if (isset($activeIds[$assignment['slot_id']])) {
                $previous->set($assignment['slot_id'], $assignment['musician_id']);
            }
        }
        foreach ($activeSlots as $slot) {
            if ($slot['blocked_assignment'] !== null) {
                $previous->set($slot['slot_id'], $slot['blocked_assignment']);
            }
        }

        $resolved = [];
        while (true) {
            $result = self::run([
                'songs' => $data['songs'],
                'musicians' => $data['musicians'],
                'existing_assignments' => [...$lockedAssignments, ...$resolved],
            ], $floor);
            $tie = null;
            foreach ($result['slots_to_decide'] as $decision) {
                if ($decision['kind'] === 'TIE') {
                    $tie = $decision;
                    break;
                }
            }
            if ($tie === null) {
                break;
            }
            $selected = null;
            $selectedKey = null;
            foreach ($tie['candidates'] as $musicianId) {
                $key = [hash('sha256', "$seed|{$tie['slot_id']}|$musicianId"), $musicianId];
                if ($selectedKey === null || strcmp($key[0], $selectedKey[0]) < 0 || ($key[0] === $selectedKey[0] && strcmp($key[1], $selectedKey[1]) < 0)) {
                    $selected = $musicianId;
                    $selectedKey = $key;
                }
            }
            $resolved[] = ['slot_id' => $tie['slot_id'], 'musician_id' => $selected, 'locked' => true];
        }

        $lockedIds = [];
        foreach ($lockedAssignments as $assignment) {
            $lockedIds[$assignment['slot_id']] = true;
        }
        $pinned = new Map();
        foreach ($resolved as $assignment) {
            $pinned->set($assignment['slot_id'], $assignment['musician_id']);
        }
        $proposalsBySlot = new Map();
        foreach ($result['assignments'] as [$slotId, $musicianId]) {
            $proposalsBySlot->set($slotId, $musicianId);
        }
        foreach ($pinned->pairs() as [$slotId, $musicianId]) {
            $proposalsBySlot->set($slotId, $musicianId);
        }

        $activeSongs = array_values(array_filter($data['songs'], static fn (array $song): bool => $song['active']));
        $finalLocked = $lockedIds + array_fill_keys($pinned->keys(), true);
        $orderedSongs = self::sortStable($activeSongs, static fn (array $a, array $b): int => [self::songClass($a, $finalLocked), $a['position']] <=> [self::songClass($b, $finalLocked), $b['position']]);
        $orderedSlots = [];
        foreach ($orderedSongs as $song) {
            array_push($orderedSlots, ...self::slotsInOrder($song));
        }
        $final = new Map();
        foreach ($lockedAssignments as $assignment) {
            $final->set($assignment['slot_id'], $assignment['musician_id']);
        }
        foreach ($pinned->pairs() as [$slotId, $musicianId]) {
            $final->set($slotId, $musicianId);
        }
        foreach ($proposalsBySlot->pairs() as [$slotId, $musicianId]) {
            $final->set($slotId, $musicianId);
        }
        $proposals = [];
        $changed = 0;
        foreach ($orderedSlots as $slot) {
            $slotId = $slot['slot_id'];
            if (isset($lockedIds[$slotId])) {
                continue;
            }
            if ($proposalsBySlot->has($slotId)) {
                $proposals[] = [$slotId, $proposalsBySlot->get($slotId)];
            }
            if ($previous->get($slotId) !== $final->get($slotId)) {
                $changed++;
            }
        }
        $reasons = $result['reasons'];
        foreach ($pinned->keys() as $slotId) {
            $reasons[$slotId] = 'Pareggio perfetto risolto con sorteggio.';
        }
        $proposalReasons = [];
        foreach ($proposals as [$slotId]) {
            if (isset($reasons[$slotId])) {
                $proposalReasons[$slotId] = $reasons[$slotId];
            }
        }
        $result['assignments'] = $proposals;
        $result['changed_count'] = $changed;
        $result['resolved_ties_count'] = count($resolved);
        $result['reasons'] = $proposalReasons;

        return $result;
    }

    /** @param array<string, mixed> $song @param array<string, mixed> $lockedIds */
    private static function songClass(array $song, array $lockedIds): int
    {
        $missing = array_values(array_filter(
            $song['slots'],
            static fn (array $slot): bool => $slot['required'] && !isset($lockedIds[$slot['slot_id']]) && $slot['candidates'] === [],
        ));
        if ($missing === []) {
            return 1;
        }
        if (count($missing) === 1 && !$missing[0]['is_vocal']) {
            return 2;
        }
        $families = array_unique(array_map(static fn (array $slot): string => mb_convert_case($slot['family'], MB_CASE_FOLD, 'UTF-8'), $missing));
        sort($families);
        if ($families === ['basso', 'batteria'] && count($missing) === 2) {
            return 3;
        }

        return 4;
    }

    /** @param array<string, mixed> $song @return list<array<string, mixed>> */
    private static function slotsInOrder(array $song): array
    {
        return self::sortStable($song['slots'], static fn (array $a, array $b): int => $a['position'] <=> $b['position']);
    }

    /**
     * @template T
     * @param list<T> $items
     * @return list<T>
     */
    public static function sortStable(array $items, callable $compare): array
    {
        $indexed = [];
        foreach (array_values($items) as $index => $item) {
            $indexed[] = [$index, $item];
        }
        usort($indexed, static fn (array $a, array $b): int => $compare($a[1], $b[1]) ?: $a[0] <=> $b[0]);

        return array_map(static fn (array $pair): mixed => $pair[1], $indexed);
    }

    /** @param list<string> $values @return list<string> */
    private static function unique(array $values): array
    {
        $seen = [];
        $result = [];
        foreach ($values as $value) {
            if (!isset($seen[$value])) {
                $seen[$value] = true;
                $result[] = $value;
            }
        }

        return $result;
    }

    /**
     * @param array<string, mixed> $slot
     * @param array<string, array<string, mixed>> $slotsById
     */
    private static function isEligible(string $musicianId, array $slot, Map $assignments, array $slotsById): bool
    {
        if (!in_array($musicianId, $slot['candidates'], true) || $assignments->has($slot['slot_id'])) {
            return false;
        }
        if ($slot['is_vocal']) {
            return true;
        }
        foreach ($assignments->pairs() as [$assignedSlotId, $assignedId]) {
            if ($assignedSlotId === $slot['slot_id']) {
                continue;
            }
            $other = $slotsById[$assignedSlotId];
            if ($assignedId === $musicianId && $other['song_id'] === $slot['song_id'] && !$other['is_vocal']) {
                return false;
            }
        }

        return true;
    }

    /**
     * @param array<string, mixed> $slot
     * @param array<array-key, mixed> $musicians
     * @param array<string, array<string, mixed>> $slotsById
     * @return list<string>
     */
    private static function eligible(array $slot, array $musicians, Map $assignments, array $slotsById): array
    {
        $result = [];
        foreach (self::unique($slot['candidates']) as $musicianId) {
            if (isset($musicians[$musicianId]) && self::isEligible($musicianId, $slot, $assignments, $slotsById)) {
                $result[] = $musicianId;
            }
        }

        return $result;
    }

    /**
     * Carico, candidature e alternative dai soli brani attivi (ALG-5).
     *
     * @param list<array<string, mixed>> $songs
     * @param array<array-key, mixed> $musicians
     * @param array<string, array<string, mixed>> $slotsById
     * @return array{0: array<string, int>, 1: array<string, int>, 2: array<string, int>}
     */
    private static function metrics(array $songs, array $musicians, Map $assignments, array $slotsById, ?string $forSongId): array
    {
        $activeSongIds = array_flip(array_column($songs, 'song_id'));
        $apps = [];
        $loads = [];
        $alternatives = [];
        foreach (array_keys($musicians) as $id) {
            $apps[(string) $id] = [];
            $loads[(string) $id] = [];
            $alternatives[(string) $id] = [];
        }
        foreach ($songs as $song) {
            foreach ($song['slots'] as $slot) {
                foreach (self::unique($slot['candidates']) as $musicianId) {
                    if (array_key_exists($musicianId, $apps)) {
                        $apps[$musicianId][$song['song_id']] = true;
                    }
                }
                if (!$assignments->has($slot['slot_id'])) {
                    foreach (self::unique($slot['candidates']) as $musicianId) {
                        if (array_key_exists($musicianId, $alternatives) && $song['song_id'] !== $forSongId) {
                            $alternatives[$musicianId][$song['song_id']] = true;
                        }
                    }
                }
            }
        }
        foreach ($assignments->pairs() as [$slotId, $musicianId]) {
            $slot = $slotsById[$slotId];
            if (isset($activeSongIds[$slot['song_id']]) && array_key_exists($musicianId, $loads)) {
                $loads[$musicianId][$slot['song_id']] = true;
            }
        }
        $count = static function (array $sets): array {
            $result = [];
            foreach ($sets as $id => $set) {
                $result[(string) $id] = count($set);
            }

            return $result;
        };

        return [$count($loads), $count($apps), $count($alternatives)];
    }
}
