<?php

declare(strict_types=1);

namespace App\Domain;

use App\Algorithm\AlgorithmService;
use App\Http\HttpError;
use App\Support\Clock;
use App\Support\Db;

/** Modifiche dal workspace admin (services/workspace_mutations.py). */
final class WorkspaceMutations
{
    private AlgorithmService $undo;

    public function __construct(private readonly Db $db)
    {
        $this->undo = new AlgorithmService($db);
    }

    private function saveUndo(int $confetturaId, string $action): void
    {
        $this->undo->saveUndo($confetturaId, $this->undo->snapshot($confetturaId), $action);
    }

    /** @return array<string, mixed> */
    private function song(int $songId): array
    {
        $song = $this->db->one('SELECT * FROM songs WHERE id = ?', [$songId]);
        if ($song === null) {
            throw new HttpError(404, 'Brano non trovato.');
        }

        return $song;
    }

    /** @return array{0: array<string, mixed>, 1: array<string, mixed>} */
    private function slotAndSong(int $slotId): array
    {
        $slot = $this->db->one('SELECT * FROM instrument_slots WHERE id = ?', [$slotId]);
        if ($slot === null) {
            throw new HttpError(404, 'Slot non trovato.');
        }

        return [$slot, $this->song((int) $slot['song_id'])];
    }

    /** Confronto come in Python: booleani salvati come 0/1. */
    private static function same(mixed $stored, mixed $value): bool
    {
        if (is_bool($value)) {
            return (bool) $stored === $value;
        }
        if (is_int($value)) {
            return $stored !== null && (int) $stored === $value;
        }

        return $stored === $value;
    }

    /** @param array<string, mixed> $changes */
    public function updateSong(int $songId, array $changes): bool
    {
        $song = $this->song($songId);
        if ($changes === [] || array_reduce(array_keys($changes), fn (bool $all, string $key): bool => $all && self::same($song[$key], $changes[$key]), true)) {
            return false;
        }

        return $this->db->transaction(function () use ($song, $songId, $changes): bool {
            $this->saveUndo((int) $song['confettura_id'], 'song_update');
            $this->db->update('songs', $songId, $changes);

            return true;
        });
    }

    /** @return array<string, mixed> */
    public function addApplication(int $musicianId, int $slotId): array
    {
        $slot = $this->db->one('SELECT * FROM instrument_slots WHERE id = ?', [$slotId]);
        if ($slot === null) {
            throw new HttpError(404, 'Slot non trovato.');
        }
        $song = $this->song((int) $slot['song_id']);
        $musician = $this->db->one('SELECT * FROM musicians WHERE id = ?', [$musicianId]);
        if ($musician === null) {
            throw new HttpError(404, 'Musicista non trovato in questa Confettura.');
        }
        if ((int) $musician['confettura_id'] !== (int) $song['confettura_id']) {
            throw new HttpError(404, 'Il musicista non appartiene a questa Confettura.');
        }
        if ($this->db->value('SELECT id FROM applications WHERE musician_id = ? AND instrument_slot_id = ?', [$musicianId, $slotId]) !== null) {
            throw new HttpError(409, 'Il musicista è già candidato per questo slot.');
        }

        return $this->db->transaction(function () use ($song, $musicianId, $slotId): array {
            $this->saveUndo((int) $song['confettura_id'], 'application_create');
            $id = $this->db->insert('applications', ['musician_id' => $musicianId, 'instrument_slot_id' => $slotId, 'source' => 'admin', 'created_at' => Clock::nowUtc()]);

            return ['id' => $id, 'musician_id' => $musicianId, 'instrument_slot_id' => $slotId, 'source' => 'admin'];
        });
    }

    /**
     * Aggiunge uno o più slot in coda al brano con un solo passo di Undo.
     *
     * @param list<array{display_name: string, family: ?string, is_required: ?bool}> $items
     * @return list<array<string, mixed>>
     */
    public function addSlots(int $songId, array $items): array
    {
        $song = $this->song($songId);
        $max = $this->db->value('SELECT MAX(position) FROM instrument_slots WHERE song_id = ?', [$songId]);
        $next = $max === null ? -1 : (int) $max;

        return $this->db->transaction(function () use ($song, $songId, $items, $next): array {
            $this->saveUndo((int) $song['confettura_id'], 'slot_create');
            $created = [];
            foreach ($items as $item) {
                $next++;
                $family = SlotFamilies::for($item['display_name'], $item['family']);
                $isRequired = $item['is_required'] ?? $family['is_required'];
                $id = $this->db->insert('instrument_slots', [
                    'song_id' => $songId, 'source_option_label' => null, 'display_name' => $item['display_name'],
                    'family' => $family['family'], 'is_vocal' => $family['is_vocal'], 'is_required' => $isRequired,
                    'position' => $next, 'admin_notes' => '',
                ]);
                $created[] = [
                    'id' => $id, 'display_name' => $item['display_name'], 'family' => $family['family'],
                    'is_vocal' => $family['is_vocal'], 'is_required' => $isRequired, 'position' => $next,
                ];
            }

            return $created;
        });
    }

    /** @param array<string, mixed> $changes */
    public function updateSlot(int $slotId, array $changes): bool
    {
        [$slot, $song] = $this->slotAndSong($slotId);
        if ($changes === [] || array_reduce(array_keys($changes), fn (bool $all, string $key): bool => $all && self::same($slot[$key], $changes[$key]), true)) {
            return false;
        }

        return $this->db->transaction(function () use ($song, $slotId, $changes): bool {
            $this->saveUndo((int) $song['confettura_id'], 'slot_update');
            $this->db->update('instrument_slots', $slotId, $changes);

            return true;
        });
    }

    /** @param array<string, mixed> $payload @return array<string, mixed> */
    public function assign(array $payload): array
    {
        $slot = $this->db->one('SELECT * FROM instrument_slots WHERE id = ?', [$payload['instrument_slot_id']]);
        if ($slot === null) {
            throw new HttpError(404, 'Slot non trovato.');
        }
        $song = $this->song((int) $slot['song_id']);
        $confetturaId = (int) $song['confettura_id'];
        $musician = $this->db->one('SELECT * FROM musicians WHERE id = ?', [$payload['musician_id']]);
        if ($musician === null || (int) $musician['confettura_id'] !== $confetturaId) {
            throw new HttpError(404, 'Musicista non trovato in questa Confettura.');
        }
        $musicianId = (int) $musician['id'];
        $slotId = (int) $slot['id'];
        $application = $this->db->value('SELECT id FROM applications WHERE instrument_slot_id = ? AND musician_id = ?', [$slotId, $musicianId]);
        if ($application === null && !$payload['allow_non_candidate']) {
            throw new HttpError(409, 'Il musicista non è candidato per questo slot.');
        }
        $assignment = $this->db->one('SELECT * FROM assignments WHERE instrument_slot_id = ?', [$slotId]);
        if ($assignment !== null && $assignment['is_locked']) {
            throw new HttpError(409, "L'assegnazione è bloccata e non può essere modificata.");
        }
        if ($assignment !== null && (int) $assignment['musician_id'] === $musicianId) {
            return self::readAssignment($assignment);
        }
        if (!$slot['is_vocal']) {
            $conflict = $this->db->value(
                'SELECT sl.display_name FROM instrument_slots sl JOIN assignments a ON a.instrument_slot_id = sl.id
                 WHERE sl.song_id = ? AND sl.id <> ? AND sl.is_vocal = false AND a.musician_id = ? LIMIT 1',
                [$song['id'], $slotId, $musicianId],
            );
            if ($conflict !== null && !$payload['allow_double_role']) {
                throw new HttpError(409, "{$musician['full_name']} ha già un ruolo non vocale in questo brano ($conflict). Conferma il doppio ruolo per assegnare anche {$slot['display_name']}.");
            }
        }

        return $this->db->transaction(function () use ($confetturaId, $application, $assignment, $musicianId, $slotId): array {
            $this->saveUndo($confetturaId, 'assignment');
            if ($application === null) {
                $this->db->insert('applications', ['musician_id' => $musicianId, 'instrument_slot_id' => $slotId, 'source' => 'admin', 'created_at' => Clock::nowUtc()]);
            }
            if ($assignment === null) {
                $id = $this->db->insert('assignments', ['instrument_slot_id' => $slotId, 'musician_id' => $musicianId, 'is_locked' => false]);
            } else {
                $id = (int) $assignment['id'];
                // Scelta manuale: il motivo dell'algoritmo non vale più.
                $this->db->update('assignments', $id, ['musician_id' => $musicianId, 'reason' => null]);
            }

            return self::readAssignment($this->db->one('SELECT * FROM assignments WHERE id = ?', [$id]));
        });
    }

    /** @param array<string, mixed> $row @return array<string, mixed> */
    private static function readAssignment(array $row): array
    {
        return ['id' => (int) $row['id'], 'instrument_slot_id' => (int) $row['instrument_slot_id'], 'musician_id' => (int) $row['musician_id'], 'is_locked' => (bool) $row['is_locked']];
    }

    /** @return array{0: array<string, mixed>, 1: int} assegnazione e Confettura */
    private function assignmentWithConfettura(int $assignmentId): array
    {
        $row = $this->db->one(
            'SELECT a.*, s.confettura_id FROM assignments a JOIN instrument_slots sl ON sl.id = a.instrument_slot_id
             JOIN songs s ON s.id = sl.song_id WHERE a.id = ?',
            [$assignmentId],
        );
        if ($row === null) {
            throw new HttpError(404, 'Assegnazione non trovata.');
        }

        return [$row, (int) $row['confettura_id']];
    }

    /** @return array<string, mixed> */
    public function setLocked(int $assignmentId, bool $locked): array
    {
        [$assignment, $confetturaId] = $this->assignmentWithConfettura($assignmentId);
        if ((bool) $assignment['is_locked'] === $locked) {
            return self::readAssignment($assignment);
        }

        return $this->db->transaction(function () use ($confetturaId, $assignmentId, $locked): array {
            $this->saveUndo($confetturaId, 'assignment_lock');
            $this->db->update('assignments', $assignmentId, ['is_locked' => $locked]);

            return self::readAssignment($this->db->one('SELECT * FROM assignments WHERE id = ?', [$assignmentId]));
        });
    }

    /** Toglie l'assegnazione; la candidatura resta (richiesta 2026-12-27). */
    public function unassign(int $assignmentId): void
    {
        [$assignment, $confetturaId] = $this->assignmentWithConfettura($assignmentId);
        if ($assignment['is_locked']) {
            throw new HttpError(409, "L'assegnazione è bloccata: sbloccala prima di toglierla.");
        }
        $this->db->transaction(function () use ($confetturaId, $assignmentId): void {
            $this->saveUndo($confetturaId, 'unassign');
            $this->db->exec('DELETE FROM assignments WHERE id = ?', [$assignmentId]);
        });
    }

    /** Blocca le assegnazioni aperte dei soli brani completi e visibili (UI-5). */
    public function lockCompleteSongs(int $confetturaId): int
    {
        $workspace = (new Workspace($this->db))->read($confetturaId);
        $complete = array_values(array_map(
            static fn (array $song): int => $song['id'],
            array_filter($workspace['songs'], static fn (array $song): bool => $song['status'] === 'complete'),
        ));
        if ($complete === []) {
            return 0;
        }
        $ids = $this->db->column(
            'SELECT a.id FROM assignments a JOIN instrument_slots sl ON sl.id = a.instrument_slot_id
             WHERE sl.song_id IN ' . Db::in($complete) . ' AND a.is_locked = false ORDER BY a.instrument_slot_id',
            $complete,
        );
        if ($ids === []) {
            return 0;
        }

        return $this->db->transaction(function () use ($confetturaId, $ids): int {
            $this->saveUndo($confetturaId, 'lock_complete_songs');
            $this->db->exec('UPDATE assignments SET is_locked = true WHERE id IN ' . Db::in($ids), $ids);

            return count($ids);
        });
    }

    /** @param array<string, mixed> $payload */
    public function move(array $payload): bool
    {
        $sourceId = $payload['source_slot_id'];
        $targetId = $payload['target_slot_id'];
        if ($sourceId === $targetId) {
            return false;
        }
        $rows = $this->db->all(
            'SELECT sl.*, s.confettura_id FROM instrument_slots sl JOIN songs s ON s.id = sl.song_id WHERE sl.id IN (?, ?)',
            [$sourceId, $targetId],
        );
        $slots = [];
        foreach ($rows as $row) {
            $slots[(int) $row['id']] = $row;
        }
        if (!isset($slots[$sourceId], $slots[$targetId])) {
            throw new HttpError(404, 'Slot non trovato.');
        }
        $source = $slots[$sourceId];
        $target = $slots[$targetId];
        if ((int) $source['confettura_id'] !== (int) $target['confettura_id']) {
            throw new HttpError(409, 'Gli slot devono appartenere alla stessa Confettura.');
        }
        $sourceAssignment = $this->db->one('SELECT * FROM assignments WHERE instrument_slot_id = ?', [$sourceId]);
        if ($sourceAssignment === null) {
            throw new HttpError(409, "Lo slot di origine non ha un'assegnazione da spostare.");
        }
        if ($sourceAssignment['is_locked']) {
            throw new HttpError(409, "L'assegnazione di origine è bloccata.");
        }
        $targetAssignment = $this->db->one('SELECT * FROM assignments WHERE instrument_slot_id = ?', [$targetId]);
        if ($targetAssignment !== null && $targetAssignment['is_locked']) {
            throw new HttpError(409, "L'assegnazione di destinazione è bloccata.");
        }
        if ($targetAssignment !== null && (int) $sourceAssignment['musician_id'] === (int) $targetAssignment['musician_id']) {
            return false;
        }
        $destinations = [[(int) $sourceAssignment['musician_id'], $target]];
        if ($targetAssignment !== null) {
            $destinations[] = [(int) $targetAssignment['musician_id'], $source];
        }
        foreach ($destinations as [$musicianId, $slot]) {
            $musician = $this->db->one('SELECT * FROM musicians WHERE id = ?', [$musicianId]);
            if ($musician === null || (int) $musician['confettura_id'] !== (int) $source['confettura_id']) {
                throw new HttpError(404, 'Musicista non trovato in questa Confettura.');
            }
            if ($this->db->value('SELECT id FROM applications WHERE instrument_slot_id = ? AND musician_id = ?', [$slot['id'], $musicianId]) === null) {
                throw new HttpError(409, 'Il musicista non è candidato per lo slot di destinazione.');
            }
            if (!$slot['is_vocal'] && $this->db->value(
                'SELECT a.id FROM assignments a JOIN instrument_slots sl ON sl.id = a.instrument_slot_id
                 WHERE sl.song_id = ? AND sl.is_vocal = false AND sl.id NOT IN (?, ?) AND a.musician_id = ? LIMIT 1',
                [$slot['song_id'], min($sourceId, $targetId), max($sourceId, $targetId), $musicianId],
            ) !== null && !$payload['allow_double_role']) {
                throw new HttpError(409, "{$musician['full_name']} ha già un ruolo non vocale in questo brano. Conferma il doppio ruolo per continuare.");
            }
        }

        return $this->db->transaction(function () use ($source, $sourceAssignment, $targetAssignment, $targetId): bool {
            $this->saveUndo((int) $source['confettura_id'], 'assignment_move');
            if ($targetAssignment === null) {
                $this->db->update('assignments', (int) $sourceAssignment['id'], ['instrument_slot_id' => $targetId, 'reason' => null]);
            } else {
                // Scambio: lo slot è unico, quindi passo per un valore temporaneo.
                $this->db->update('assignments', (int) $sourceAssignment['id'], ['musician_id' => (int) $targetAssignment['musician_id'], 'reason' => null]);
                $this->db->update('assignments', (int) $targetAssignment['id'], ['musician_id' => (int) $sourceAssignment['musician_id'], 'reason' => null]);
            }

            return true;
        });
    }

    /** @param list<int> $requested */
    public function reorder(int $confetturaId, array $requested): bool
    {
        $ids = array_map('intval', $this->db->column(
            "SELECT id FROM songs WHERE confettura_id = ? AND (proposal_status IS NULL OR proposal_status = 'accepted') ORDER BY position, id",
            [$confetturaId],
        ));
        if ($ids === []) {
            throw new HttpError(404, 'Confettura non trovata o senza brani.');
        }
        $sortedCurrent = $ids;
        sort($sortedCurrent);
        $sortedRequested = array_values(array_unique($requested));
        sort($sortedRequested);
        if (count($requested) !== count($ids) || count(array_unique($requested)) !== count($requested) || $sortedRequested !== $sortedCurrent) {
            throw new HttpError(409, "L'ordine deve contenere una volta ciascun brano di questa Confettura.");
        }
        if ($requested === $ids) {
            return false;
        }

        return $this->db->transaction(function () use ($confetturaId, $requested): bool {
            $this->saveUndo($confetturaId, 'song_reorder');
            foreach ($requested as $position => $songId) {
                $this->db->update('songs', $songId, ['position' => $position]);
            }

            return true;
        });
    }

    /** @return array<string, int> */
    public function songDeleteImpact(int $songId): array
    {
        $this->song($songId);
        $slotIds = array_map('intval', $this->db->column('SELECT id FROM instrument_slots WHERE song_id = ?', [$songId]));

        return [
            'slots' => count($slotIds),
            'applications' => $slotIds === [] ? 0 : (int) $this->db->value('SELECT COUNT(*) FROM applications WHERE instrument_slot_id IN ' . Db::in($slotIds), $slotIds),
            'assignments' => $slotIds === [] ? 0 : (int) $this->db->value('SELECT COUNT(*) FROM assignments WHERE instrument_slot_id IN ' . Db::in($slotIds), $slotIds),
            'notes' => (int) $this->db->value('SELECT COUNT(*) FROM application_comments WHERE song_id = ?', [$songId]),
            'preferences' => (int) $this->db->value('SELECT COUNT(*) FROM admin_preferences WHERE song_id = ?', [$songId]),
        ];
    }

    /** @return array<string, int> */
    public function slotDeleteImpact(int $slotId): array
    {
        $this->slotAndSong($slotId);

        return [
            'slots' => 1,
            'applications' => (int) $this->db->value('SELECT COUNT(*) FROM applications WHERE instrument_slot_id = ?', [$slotId]),
            'assignments' => (int) $this->db->value('SELECT COUNT(*) FROM assignments WHERE instrument_slot_id = ?', [$slotId]),
            'notes' => 0,
            'preferences' => 0,
        ];
    }

    /** Cancella definitivamente un brano con slot, candidature, assegnazioni e note. */
    public function deleteSong(int $songId): void
    {
        $song = $this->song($songId);
        $this->db->transaction(function () use ($song, $songId): void {
            $this->db->exec('DELETE FROM instrument_slots WHERE song_id = ?', [$songId]);
            $this->db->exec('DELETE FROM application_comments WHERE song_id = ?', [$songId]);
            $this->db->exec('DELETE FROM admin_preferences WHERE song_id = ?', [$songId]);
            $this->db->exec('DELETE FROM musician_favorite_songs WHERE song_id = ?', [$songId]);
            $this->db->exec('DELETE FROM songs WHERE id = ?', [$songId]);
            // Gli undo salvati prima puntano a righe che non esistono più.
            $this->db->exec('DELETE FROM undo_states WHERE confettura_id = ?', [$song['confettura_id']]);
        });
    }

    /** Cancella definitivamente uno slot con candidature e assegnazione. */
    public function deleteSlot(int $slotId): void
    {
        [, $song] = $this->slotAndSong($slotId);
        $this->db->transaction(function () use ($song, $slotId): void {
            $this->db->exec('DELETE FROM instrument_slots WHERE id = ?', [$slotId]);
            $this->db->exec('DELETE FROM undo_states WHERE confettura_id = ?', [$song['confettura_id']]);
        });
    }
}
