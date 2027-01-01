<?php

declare(strict_types=1);

namespace App\Algorithm;

use App\Domain\UndoDescription;
use App\Http\HttpError;
use App\Support\Clock;
use App\Support\Db;

/**
 * Adattatore tra database e algoritmo puro, con salvataggio atomico e
 * annulla (services/algorithm_run.py).
 */
final class AlgorithmService
{
    private const OFFICIAL = "(s.proposal_status IS NULL OR s.proposal_status = 'accepted')";

    public function __construct(private readonly Db $db)
    {
    }

    /**
     * Carica e adatta i dati di una Confettura al modulo puro (ALG-4, ALG-7).
     *
     * @return array<string, mixed>
     */
    public function load(int $confetturaId): array
    {
        $songs = $this->db->all('SELECT s.* FROM songs s WHERE s.confettura_id = ? AND ' . self::OFFICIAL . ' ORDER BY s.position, s.id', [$confetturaId]);
        $songIds = array_map(static fn (array $s): int => (int) $s['id'], $songs);
        $slots = $songIds === [] ? [] : $this->db->all('SELECT * FROM instrument_slots WHERE song_id IN ' . Db::in($songIds) . ' ORDER BY position, id', $songIds);
        $slotIds = array_map(static fn (array $s): int => (int) $s['id'], $slots);
        $applications = $slotIds === [] ? [] : $this->db->all(
            'SELECT musician_id, instrument_slot_id FROM applications WHERE instrument_slot_id IN ' . Db::in($slotIds) . ' ORDER BY instrument_slot_id, musician_id',
            $slotIds,
        );
        $musicians = $this->db->all('SELECT * FROM musicians WHERE confettura_id = ? ORDER BY id', [$confetturaId]);
        $preferences = $this->db->all(
            'SELECT p.musician_id, p.song_id FROM admin_preferences p JOIN musicians m ON m.id = p.musician_id WHERE m.confettura_id = ? ORDER BY p.musician_id, p.song_id',
            [$confetturaId],
        );
        $favorites = $this->db->all(
            'SELECT f.musician_id, f.song_id FROM musician_favorite_songs f JOIN musicians m ON m.id = f.musician_id WHERE m.confettura_id = ? ORDER BY f.musician_id, f.song_id',
            [$confetturaId],
        );
        $previousLoads = $this->previousLoads($confetturaId, $musicians);
        $assignments = $this->db->all(
            'SELECT a.instrument_slot_id, a.musician_id, a.is_locked FROM assignments a
             JOIN instrument_slots sl ON sl.id = a.instrument_slot_id JOIN songs s ON s.id = sl.song_id
             WHERE s.confettura_id = ? ORDER BY a.instrument_slot_id',
            [$confetturaId],
        );

        $candidatesBySlot = [];
        foreach ($applications as $row) {
            $candidatesBySlot[(int) $row['instrument_slot_id']][] = (string) $row['musician_id'];
        }
        $preferencesBy = [];
        foreach ($preferences as $row) {
            $preferencesBy[(int) $row['musician_id']][] = (string) $row['song_id'];
        }
        $favoritesBy = [];
        foreach ($favorites as $row) {
            $favoritesBy[(int) $row['musician_id']][] = (string) $row['song_id'];
        }
        $musicianIds = array_flip(array_map(static fn (array $m): int => (int) $m['id'], $musicians));
        $assignmentBySlot = [];
        foreach ($assignments as $row) {
            $assignmentBySlot[(int) $row['instrument_slot_id']] = [
                'slot_id' => (string) $row['instrument_slot_id'],
                'musician_id' => (string) $row['musician_id'],
                'locked' => (bool) $row['is_locked'],
            ];
        }
        foreach ($applications as $row) {
            if (!isset($musicianIds[(int) $row['musician_id']])) {
                throw new HttpError(409, "Una candidatura fa riferimento a un musicista di un'altra Confettura.");
            }
        }
        $songIdSet = array_flip($songIds);
        foreach ($preferences as $row) {
            if (!isset($songIdSet[(int) $row['song_id']])) {
                throw new HttpError(409, "Una preferenza fa riferimento a un brano di un'altra Confettura.");
            }
        }
        foreach ($assignmentBySlot as $assignment) {
            if (!isset($musicianIds[(int) $assignment['musician_id']])) {
                throw new HttpError(409, "Un'assegnazione fa riferimento a un musicista di un'altra Confettura.");
            }
        }

        $slotsBySong = [];
        foreach ($slots as $slot) {
            $saved = $assignmentBySlot[(int) $slot['id']] ?? null;
            $slotsBySong[(int) $slot['song_id']][] = [
                'slot_id' => (string) $slot['id'],
                'song_id' => (string) $slot['song_id'],
                'family' => $slot['family'],
                'is_vocal' => (bool) $slot['is_vocal'],
                'required' => (bool) $slot['is_required'],
                'position' => (int) $slot['position'],
                'candidates' => $candidatesBySlot[(int) $slot['id']] ?? [],
                'blocked_assignment' => $saved !== null && $saved['locked'] ? $saved['musician_id'] : null,
            ];
        }
        $musicianData = [];
        foreach ($musicians as $musician) {
            $id = (int) $musician['id'];
            $musicianData[(string) $id] = [
                'musician_id' => (string) $id,
                'preferred_song_ids' => $preferencesBy[$id] ?? [],
                'favorite_song_ids' => $favoritesBy[$id] ?? [],
                'max_songs' => $musician['max_songs'] === null ? null : (int) $musician['max_songs'],
                'previous_load' => $previousLoads[$id],
                'is_organizer' => (bool) $musician['is_organizer'],
                'full_name' => $musician['full_name'],
            ];
        }

        return [
            'songs' => array_map(static fn (array $song): array => [
                'song_id' => (string) $song['id'],
                'active' => !$song['is_hidden'],
                'position' => (int) $song['position'],
                'slots' => $slotsBySong[(int) $song['id']] ?? [],
            ], $songs),
            'musicians' => $musicianData,
            'existing_assignments' => array_values($assignmentBySlot),
        ];
    }

    /**
     * Brani suonati da ciascuno nella Confettura precedente, per la rotazione (K8).
     *
     * @param list<array<string, mixed>> $musicians
     * @return array<int, int>
     */
    private function previousLoads(int $confetturaId, array $musicians): array
    {
        $zero = [];
        foreach ($musicians as $musician) {
            $zero[(int) $musician['id']] = 0;
        }
        $current = $this->db->one('SELECT * FROM confetture WHERE id = ?', [$confetturaId]);
        if ($current === null) {
            return $zero;
        }
        $previous = $this->db->one(
            'SELECT * FROM confetture WHERE id <> ? AND (event_date < ? OR (event_date = ? AND id < ?)) ORDER BY event_date DESC, id DESC LIMIT 1',
            [$confetturaId, $current['event_date'], $current['event_date'], $confetturaId],
        );
        if ($previous === null) {
            return $zero;
        }
        $rows = $this->db->all(
            'SELECT m.id, m.site_user_id, m.full_name, COUNT(DISTINCT s.id) AS songs FROM musicians m
             JOIN assignments a ON a.musician_id = m.id JOIN instrument_slots sl ON sl.id = a.instrument_slot_id
             JOIN songs s ON s.id = sl.song_id WHERE m.confettura_id = ? AND s.is_hidden = false GROUP BY m.id, m.site_user_id, m.full_name
             ORDER BY m.id',
            [$previous['id']],
        );
        $byUser = [];
        $byName = [];
        foreach ($rows as $row) {
            if ($row['site_user_id'] !== null) {
                $byUser[(int) $row['site_user_id']] = (int) $row['songs'];
            }
            $byName[mb_convert_case($row['full_name'], MB_CASE_FOLD, 'UTF-8')] = (int) $row['songs'];
        }
        $loads = [];
        foreach ($musicians as $musician) {
            $userId = $musician['site_user_id'] === null ? null : (int) $musician['site_user_id'];
            $loads[(int) $musician['id']] = $userId !== null && isset($byUser[$userId])
                ? $byUser[$userId]
                : ($byName[mb_convert_case($musician['full_name'], MB_CASE_FOLD, 'UTF-8')] ?? 0);
        }

        return $loads;
    }

    /** @return array<string, mixed> */
    public function run(int $confetturaId): array
    {
        $this->requireConfettura($confetturaId);

        return $this->db->transaction(function () use ($confetturaId): array {
            $data = $this->load($confetturaId);
            $state = $this->snapshot($confetturaId);
            $result = self::engine(static fn (): array => Engine::run($data));
            $this->saveUndo($confetturaId, $state, 'algorithm_run');
            $this->replaceProposals($confetturaId, $result);

            return $result;
        });
    }

    /** @return array<string, mixed> */
    public function resolveTies(int $confetturaId): array
    {
        $this->requireConfettura($confetturaId);

        return $this->db->transaction(function () use ($confetturaId): array {
            $data = $this->load($confetturaId);
            // Seme fisso per Confettura: il sorteggio è ripetibile a parità di dati.
            $result = self::engine(static fn (): array => Engine::resolveTies($data, "confettura-$confetturaId"));
            if ($result['resolved_ties_count'] === 0) {
                throw new HttpError(409, 'Non ci sono pareggi da risolvere.');
            }
            $this->saveUndo($confetturaId, $this->snapshot($confetturaId), 'resolve_ties');
            $this->replaceProposals($confetturaId, $result);

            return $result;
        });
    }

    /** I conflitti nei dati (ValueError in Python) diventano 409. */
    public static function engine(callable $work): array
    {
        try {
            return $work();
        } catch (\UnexpectedValueException $error) {
            throw new HttpError(409, $error->getMessage());
        }
    }

    /** Risultato dell'algoritmo nel formato API (AlgorithmRunRead). @param array<string, mixed> $result @return array<string, mixed> */
    public static function serialize(array $result): array
    {
        return [
            'assignments' => array_map(static fn (array $pair): array => ['slot_id' => (int) $pair[0], 'musician_id' => (int) $pair[1]], $result['assignments']),
            'slots_to_decide' => array_map(static fn (array $decision): array => [
                'slot_id' => (int) $decision['slot_id'],
                'kind' => $decision['kind'],
                'candidates' => array_map('intval', $decision['candidates']),
            ], $result['slots_to_decide']),
            'critical' => array_map(static fn (array $issue): array => [
                'musician_id' => (int) $issue['musician_id'],
                'kind' => $issue['kind'],
                'options' => array_map(static fn (array $option): array => [
                    'slot_id' => (int) $option['slot_id'],
                    'assigned_musician_id' => $option['assigned_musician_id'] === null ? null : (int) $option['assigned_musician_id'],
                    'locked' => $option['locked'],
                ], $issue['options']),
            ], $result['critical']),
            'changed_count' => $result['changed_count'],
            'resolved_ties_count' => $result['resolved_ties_count'],
        ];
    }

    private function requireConfettura(int $confetturaId): void
    {
        if ($this->db->value('SELECT id FROM confetture WHERE id = ?', [$confetturaId]) === null) {
            throw new HttpError(404, 'Confettura non trovata.');
        }
    }

    /** Sostituisce solo assegnazioni non bloccate dei brani attivi (ALG-3, ALG-4). @param array<string, mixed> $result */
    private function replaceProposals(int $confetturaId, array $result): void
    {
        $this->db->exec(
            'DELETE a FROM assignments a JOIN instrument_slots sl ON sl.id = a.instrument_slot_id JOIN songs s ON s.id = sl.song_id
             WHERE s.confettura_id = ? AND s.is_hidden = false AND ' . self::OFFICIAL . ' AND a.is_locked = false',
            [$confetturaId],
        );
        foreach ($result['assignments'] as [$slotId, $musicianId]) {
            $this->db->insert('assignments', [
                'instrument_slot_id' => (int) $slotId,
                'musician_id' => (int) $musicianId,
                'is_locked' => false,
                'reason' => $result['reasons'][$slotId] ?? null,
            ]);
        }
    }

    /** Stato modificabile della Confettura prima dell'operazione, JSON con chiavi ordinate. */
    public function snapshot(int $confetturaId): string
    {
        $songs = $this->db->all('SELECT * FROM songs WHERE confettura_id = ? ORDER BY id', [$confetturaId]);
        $songIds = array_map(static fn (array $s): int => (int) $s['id'], $songs);
        $slots = $songIds === [] ? [] : $this->db->all('SELECT * FROM instrument_slots WHERE song_id IN ' . Db::in($songIds) . ' ORDER BY id', $songIds);
        $slotIds = array_map(static fn (array $s): int => (int) $s['id'], $slots);
        $applications = $slotIds === [] ? [] : $this->db->all(
            'SELECT instrument_slot_id, musician_id, source FROM applications WHERE instrument_slot_id IN ' . Db::in($slotIds) . ' ORDER BY instrument_slot_id, musician_id',
            $slotIds,
        );
        $assignments = $this->db->all(
            'SELECT a.id, a.instrument_slot_id, a.musician_id, a.is_locked, a.reason FROM assignments a
             JOIN instrument_slots sl ON sl.id = a.instrument_slot_id JOIN songs s ON s.id = sl.song_id
             WHERE s.confettura_id = ? ORDER BY a.instrument_slot_id',
            [$confetturaId],
        );
        $state = [
            'applications' => array_map(static fn (array $row): array => [
                'instrument_slot_id' => (int) $row['instrument_slot_id'], 'musician_id' => (int) $row['musician_id'], 'source' => $row['source'],
            ], $applications),
            'assignments' => array_map(static fn (array $row): array => [
                'id' => (int) $row['id'], 'instrument_slot_id' => (int) $row['instrument_slot_id'], 'is_locked' => (bool) $row['is_locked'],
                'musician_id' => (int) $row['musician_id'], 'reason' => $row['reason'],
            ], $assignments),
            'slots' => array_map(static fn (array $slot): array => [
                'admin_notes' => $slot['admin_notes'], 'display_name' => $slot['display_name'], 'family' => $slot['family'],
                'id' => (int) $slot['id'], 'is_required' => (bool) $slot['is_required'], 'is_vocal' => (bool) $slot['is_vocal'],
                'position' => (int) $slot['position'], 'song_id' => (int) $slot['song_id'],
            ], $slots),
            'songs' => array_map(static fn (array $song): array => [
                'admin_notes' => $song['admin_notes'], 'id' => (int) $song['id'], 'is_admin_validated' => (bool) $song['is_admin_validated'],
                'is_hidden' => (bool) $song['is_hidden'], 'position' => (int) $song['position'], 'public_notes' => $song['public_notes'],
                'title' => $song['title'], 'tonality' => $song['tonality'],
            ], $songs),
        ];

        return self::sortedJson($state);
    }

    /** Come json.dumps(separators=(",", ":"), sort_keys=True) di Python. */
    public static function sortedJson(mixed $value): string
    {
        $sort = static function (mixed $v) use (&$sort): mixed {
            if (is_array($v)) {
                if (!array_is_list($v)) {
                    ksort($v, SORT_STRING);
                }

                return array_map($sort, $v);
            }

            return $v;
        };
        $encoded = json_encode($sort($value), JSON_THROW_ON_ERROR | JSON_PRESERVE_ZERO_FRACTION);

        // Python non scappa «/», PHP sì: allineo; i non ASCII restano \uXXXX come in Python.
        return str_replace('\/', '/', $encoded);
    }

    /** Salva uno snapshot prima dell'operazione e tiene gli ultimi 20 (UI-6). */
    public function saveUndo(int $confetturaId, string $state, string $actionType): void
    {
        $this->db->insert('undo_states', [
            'confettura_id' => $confetturaId, 'action_type' => $actionType, 'state_json' => $state, 'created_at' => Clock::nowUtc(),
        ]);
        $old = $this->db->column(
            'SELECT id FROM undo_states WHERE confettura_id = ? ORDER BY created_at DESC, id DESC LIMIT 18446744073709551615 OFFSET 20',
            [$confetturaId],
        );
        if ($old !== []) {
            $this->db->exec('DELETE FROM undo_states WHERE id IN ' . Db::in($old), $old);
        }
    }

    /** Ripristina l'ultimo stato salvato (A16, UI-6). @return array<string, mixed> */
    public function undo(int $confetturaId): array
    {
        $this->requireConfettura($confetturaId);

        return $this->db->transaction(function () use ($confetturaId): array {
            $undo = $this->db->one('SELECT * FROM undo_states WHERE confettura_id = ? ORDER BY created_at DESC, id DESC LIMIT 1', [$confetturaId]);
            if ($undo === null) {
                throw new HttpError(409, 'Non ci sono operazioni da annullare.');
            }
            $snapshot = self::parseUndo($undo['state_json']);
            $incompatible = 'Lo stato Undo non è più compatibile con la struttura della Confettura.';
            $action = $undo['action_type'];
            $current = json_decode($this->snapshot($confetturaId), true, 512, JSON_THROW_ON_ERROR);
            $musicians = [];
            foreach ($this->db->all('SELECT id, full_name FROM musicians WHERE confettura_id = ?', [$confetturaId]) as $row) {
                $musicians[(int) $row['id']] = $row['full_name'];
            }
            $slotsById = array_column($current['slots'], null, 'id');
            // Le canzoni proposte appartengono agli utenti: l'Undo non le tocca.
            $official = array_flip(array_map('intval', $this->db->column('SELECT s.id FROM songs s WHERE s.confettura_id = ? AND ' . self::OFFICIAL, [$confetturaId])));
            foreach ($snapshot['assignments'] as $item) {
                if (!isset($slotsById[$item['instrument_slot_id']]) || !isset($musicians[$item['musician_id']])) {
                    throw new HttpError(409, $incompatible);
                }
            }

            // I voti degli utenti non si annullano mai (richiesta 2027-01-01):
            // tolgo solo le candidature aggiunte dall'admin dopo lo snapshot.
            $pair = static fn (array $item): string => $item['instrument_slot_id'] . ':' . $item['musician_id'];
            $removedApplications = [];
            if (isset($snapshot['applications'])) {
                $known = array_flip(array_map($pair, $snapshot['applications']));
                $removedApplications = array_values(array_filter(
                    $current['applications'],
                    static fn (array $item): bool => $item['source'] === 'admin' && !isset($known[$pair($item)]),
                ));
            }
            $addedSlots = [];
            $keptSlots = [];
            if ($action === 'slot_create' && isset($snapshot['slots'])) {
                $oldSlots = array_flip(array_column($snapshot['slots'], 'id'));
                $oldSongs = array_flip(array_column($snapshot['songs'], 'id'));
                $voted = [];
                foreach ($current['applications'] as $item) {
                    if ($item['source'] !== 'admin') {
                        $voted[$item['instrument_slot_id']] = true;
                    }
                }
                $addedSlots = array_values(array_filter(
                    $current['slots'],
                    static fn (array $item): bool => !isset($oldSlots[$item['id']]) && isset($oldSongs[$item['song_id']], $official[$item['song_id']]),
                ));
                $keptSlots = array_values(array_filter($addedSlots, static fn (array $item): bool => isset($voted[$item['id']])));
            }
            $description = UndoDescription::describe($action, $current, $snapshot, $musicians, $addedSlots, $keptSlots, $removedApplications);

            if ($slotsById !== []) {
                $this->db->exec('DELETE FROM assignments WHERE instrument_slot_id IN ' . Db::in(array_keys($slotsById)), array_keys($slotsById));
            }
            foreach ($removedApplications as $item) {
                $this->db->exec('DELETE FROM applications WHERE instrument_slot_id = ? AND musician_id = ?', [$item['instrument_slot_id'], $item['musician_id']]);
            }
            $removedSlots = array_values(array_diff(array_column($addedSlots, 'id'), array_column($keptSlots, 'id')));
            if ($removedSlots !== []) {
                $this->db->exec('DELETE FROM instrument_slots WHERE id IN ' . Db::in($removedSlots), $removedSlots);
            }
            foreach ($snapshot['songs'] ?? [] as $item) {
                if (!isset($official[$item['id']])) {
                    continue;
                }
                if ($action === 'song_reorder' && array_key_exists('position', $item)) {
                    $this->db->update('songs', $item['id'], ['position' => $item['position']]);
                } elseif ($action === 'song_update') {
                    $this->db->update('songs', $item['id'], [
                        'title' => $item['title'], 'tonality' => $item['tonality'], 'public_notes' => $item['public_notes'],
                        'admin_notes' => $item['admin_notes'], 'is_hidden' => $item['is_hidden'], 'is_admin_validated' => $item['is_admin_validated'],
                    ]);
                }
            }
            if ($action === 'slot_update') {
                foreach ($snapshot['slots'] ?? [] as $item) {
                    if (!isset($slotsById[$item['id']], $official[$slotsById[$item['id']]['song_id']])) {
                        continue;
                    }
                    $this->db->update('instrument_slots', $item['id'], [
                        'display_name' => $item['display_name'], 'family' => $item['family'], 'is_vocal' => $item['is_vocal'],
                        'is_required' => $item['is_required'], 'position' => $item['position'], 'admin_notes' => $item['admin_notes'],
                    ]);
                }
            }
            foreach ($snapshot['assignments'] as $item) {
                $this->db->insert('assignments', [
                    'id' => $item['id'], 'instrument_slot_id' => $item['instrument_slot_id'], 'musician_id' => $item['musician_id'],
                    'is_locked' => $item['is_locked'], 'reason' => is_string($item['reason'] ?? null) ? $item['reason'] : null,
                ]);
            }
            $this->db->exec('DELETE FROM undo_states WHERE id = ?', [$undo['id']]);

            return [
                'restored' => true,
                'action_type' => $action,
                'description' => $description,
                'assignments' => array_map(static fn (array $item): array => [
                    'slot_id' => $item['instrument_slot_id'], 'musician_id' => $item['musician_id'], 'is_locked' => $item['is_locked'],
                ], $snapshot['assignments']),
            ];
        });
    }

    /** Valida il formato dello snapshot prima di ripristinare righe. @return array<string, mixed> */
    public static function parseUndo(string $json): array
    {
        $snapshot = json_decode($json, true);
        if ($snapshot === null && trim($json) !== 'null') {
            throw new HttpError(409, 'Lo stato Undo salvato non è un JSON valido.');
        }
        if (!is_array($snapshot) || array_is_list($snapshot) && $snapshot !== [] || !is_array($snapshot['assignments'] ?? null) || !array_is_list($snapshot['assignments'])) {
            throw new HttpError(409, 'Lo stato Undo salvato non contiene le assegnazioni.');
        }
        $parsed = ['assignments' => $snapshot['assignments']];
        foreach (['applications', 'songs', 'slots'] as $collection) {
            if (!array_key_exists($collection, $snapshot)) {
                continue;
            }
            if (!is_array($snapshot[$collection]) || !array_is_list($snapshot[$collection])) {
                throw new HttpError(409, "Lo stato Undo contiene $collection non validi.");
            }
            $parsed[$collection] = $snapshot[$collection];
        }
        $isInt = static fn (mixed $v): bool => is_int($v);
        foreach ($parsed['assignments'] as $item) {
            if (!is_array($item) || !$isInt($item['id'] ?? null) || !$isInt($item['instrument_slot_id'] ?? null) || !$isInt($item['musician_id'] ?? null) || !is_bool($item['is_locked'] ?? null)) {
                throw new HttpError(409, "Lo stato Undo contiene un'assegnazione non valida.");
            }
        }
        if (count(array_unique(array_column($parsed['assignments'], 'instrument_slot_id'))) !== count($parsed['assignments'])) {
            throw new HttpError(409, 'Lo stato Undo contiene slot duplicati.');
        }
        foreach ($parsed['applications'] ?? [] as $item) {
            if (!is_array($item) || !$isInt($item['instrument_slot_id'] ?? null) || !$isInt($item['musician_id'] ?? null) || !in_array($item['source'] ?? null, ['csv', 'admin', 'form'], true)) {
                throw new HttpError(409, 'Lo stato Undo contiene una candidatura non valida.');
            }
        }
        $pairs = array_map(static fn (array $item): string => $item['instrument_slot_id'] . ':' . $item['musician_id'], $parsed['applications'] ?? []);
        if (count(array_unique($pairs)) !== count($pairs)) {
            throw new HttpError(409, 'Lo stato Undo contiene candidature duplicate.');
        }
        // Come il Python: «songs» e «slots» sono obbligatori una volta validate le candidature.
        if (!isset($parsed['songs']) || !isset($parsed['slots'])) {
            throw new HttpError(500, 'Internal Server Error');
        }
        foreach ($parsed['songs'] as $item) {
            if (!is_array($item) || !$isInt($item['id'] ?? null) || !is_string($item['title'] ?? null)
                || (array_key_exists('position', $item) && !$isInt($item['position']))
                || (($item['tonality'] ?? null) !== null && !is_string($item['tonality']))
                || !is_string($item['public_notes'] ?? null) || !is_string($item['admin_notes'] ?? null)
                || !is_bool($item['is_hidden'] ?? null) || !is_bool($item['is_admin_validated'] ?? null)) {
                throw new HttpError(409, 'Lo stato Undo contiene un brano non valido.');
            }
        }
        foreach ($parsed['slots'] as $item) {
            if (!is_array($item) || !$isInt($item['id'] ?? null) || !$isInt($item['song_id'] ?? null) || !is_string($item['display_name'] ?? null)
                || !is_string($item['family'] ?? null) || !is_bool($item['is_vocal'] ?? null) || !is_bool($item['is_required'] ?? null)
                || !$isInt($item['position'] ?? null) || !is_string($item['admin_notes'] ?? null)) {
                throw new HttpError(409, 'Lo stato Undo contiene uno slot non valido.');
            }
        }
        if (count(array_unique(array_column($parsed['songs'], 'id'))) !== count($parsed['songs'])) {
            throw new HttpError(409, 'Lo stato Undo contiene brani duplicati.');
        }
        if (count(array_unique(array_column($parsed['slots'], 'id'))) !== count($parsed['slots'])) {
            throw new HttpError(409, 'Lo stato Undo contiene slot duplicati.');
        }

        return $parsed;
    }
}
