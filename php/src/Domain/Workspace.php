<?php

declare(strict_types=1);

namespace App\Domain;

use App\Algorithm\AlgorithmService;
use App\Algorithm\Engine;
use App\Http\HttpError;
use App\Support\Db;
use App\Support\Dt;

/**
 * Workspace admin con tutto lo stato derivato ricalcolato a ogni lettura
 * (services/workspace.py, ANA-1–ANA-5, EXT-1–EXT-3).
 */
final class Workspace
{
    public const FLOOR = 3;

    public function __construct(private readonly Db $db)
    {
    }

    public static function fold(string $value): string
    {
        return mb_convert_case($value, MB_CASE_FOLD, 'UTF-8');
    }

    /** Media come statistics.mean: sempre float in uscita. @param list<int> $values */
    private static function mean(array $values): float
    {
        return $values === [] ? 0.0 : (float) (array_sum($values) / count($values));
    }

    /**
     * Completezza e regola quasi-completo del brano (MUS-6, MUS-7).
     *
     * @param array<string, mixed> $song
     * @param list<array<string, mixed>> $slots
     * @param array<int, array<string, mixed>> $assignments
     * @return array{status: string, missing: list<array<string, mixed>>, required: int, covered: int}
     */
    public static function songStats(array $song, array $slots, array $assignments): array
    {
        $required = array_values(array_filter($slots, static fn (array $slot): bool => (bool) $slot['is_required']));
        $missing = array_values(array_filter($required, static fn (array $slot): bool => !isset($assignments[(int) $slot['id']])));
        if ($song['is_hidden']) {
            $status = 'hidden';
        } elseif ($missing === []) {
            $status = 'complete';
        } else {
            $families = array_values(array_unique(array_map(static fn (array $s): string => self::fold($s['family']), $missing)));
            sort($families);
            $almost = $song['almost_rule'] === 'auto' && (
                (count($missing) === 1 && !$missing[0]['is_vocal'])
                || (count($missing) === 2 && $families === ['basso', 'batteria'])
            );
            $status = $almost ? 'almost_complete' : 'incomplete';
        }

        return ['status' => $status, 'missing' => $missing, 'required' => count($required), 'covered' => count($required) - count($missing)];
    }

    /** @return array<string, mixed> */
    public function read(int $confetturaId): array
    {
        $confettura = $this->db->one('SELECT * FROM confetture WHERE id = ?', [$confetturaId]);
        if ($confettura === null) {
            throw new HttpError(404, 'Confettura non trovata.');
        }
        $songs = $this->db->all(
            "SELECT * FROM songs WHERE confettura_id = ? AND (proposal_status IS NULL OR proposal_status = 'accepted') ORDER BY position, id",
            [$confetturaId],
        );
        $wishes = $this->voterWishes($confetturaId);
        $songsById = [];
        foreach ($songs as $song) {
            $songsById[(int) $song['id']] = $song;
        }
        $songIds = array_keys($songsById);
        $slots = $songIds === [] ? [] : $this->db->all('SELECT * FROM instrument_slots WHERE song_id IN ' . Db::in($songIds) . ' ORDER BY song_id, position, id', $songIds);
        $musicians = $this->db->all('SELECT * FROM musicians WHERE confettura_id = ? ORDER BY id', [$confetturaId]);
        $slotIds = array_map(static fn (array $s): int => (int) $s['id'], $slots);
        $applicationRows = $slotIds === [] ? [] : $this->db->all(
            'SELECT musician_id, instrument_slot_id FROM applications WHERE instrument_slot_id IN ' . Db::in($slotIds) . ' ORDER BY instrument_slot_id, musician_id',
            $slotIds,
        );
        $assignmentRows = $songIds === [] ? [] : $this->db->all(
            'SELECT a.id, a.instrument_slot_id, a.musician_id, a.is_locked, a.reason FROM assignments a
             JOIN instrument_slots sl ON sl.id = a.instrument_slot_id JOIN songs s ON s.id = sl.song_id
             WHERE s.confettura_id = ? ORDER BY a.instrument_slot_id',
            [$confetturaId],
        );
        $publishedCount = (int) $this->db->value('SELECT COUNT(id) FROM published_snapshots WHERE confettura_id = ?', [$confetturaId]);

        $musiciansById = [];
        foreach ($musicians as $musician) {
            $musiciansById[(int) $musician['id']] = $musician;
        }
        $slotsById = [];
        $slotsBySong = array_fill_keys($songIds, []);
        $applicationsBySlot = [];
        foreach ($slots as $slot) {
            $slotsById[(int) $slot['id']] = $slot;
            $slotsBySong[(int) $slot['song_id']][] = $slot;
            $applicationsBySlot[(int) $slot['id']] = [];
        }
        $applicationSlots = array_fill_keys(array_keys($musiciansById), []);
        foreach ($applicationRows as $row) {
            $musicianId = (int) $row['musician_id'];
            $slotId = (int) $row['instrument_slot_id'];
            if (!isset($musiciansById[$musicianId]) || !isset($slotsById[$slotId])) {
                throw new HttpError(409, 'Una candidatura non appartiene alla Confettura.');
            }
            $applicationsBySlot[$slotId][] = $musicianId;
            $applicationSlots[$musicianId][] = $slotId;
        }
        $assignments = [];
        foreach ($assignmentRows as $row) {
            $assignments[(int) $row['instrument_slot_id']] = $row;
            if (!isset($musiciansById[(int) $row['musician_id']])) {
                throw new HttpError(409, "Un'assegnazione non appartiene alla Confettura.");
            }
        }

        $stats = [];
        foreach ($songs as $song) {
            $stats[(int) $song['id']] = self::songStats($song, $slotsBySong[(int) $song['id']], $assignments);
        }

        // Le chiavi delle famiglie sono stringhe: le prefisso per non farle
        // convertire in interi dagli array PHP (famiglie dal nome numerico).
        $familyNames = [];
        $familyCounts = array_fill_keys(array_keys($musiciansById), []);
        $familySongs = array_fill_keys(array_keys($musiciansById), []);
        $songApplications = array_fill_keys(array_keys($musiciansById), []);
        $songLoads = array_fill_keys(array_keys($musiciansById), []);
        $familyLoads = array_fill_keys(array_keys($musiciansById), []);
        foreach ($applicationSlots as $musicianId => $ids) {
            foreach ($ids as $slotId) {
                $slot = $slotsById[$slotId];
                $song = $songsById[(int) $slot['song_id']];
                if ($song['is_hidden']) {
                    continue;
                }
                $key = 'f' . self::fold($slot['family']);
                $familyNames[$key] ??= $slot['family'];
                $familyCounts[$musicianId][$key] = ($familyCounts[$musicianId][$key] ?? 0) + 1;
                $familySongs[$musicianId][$key][(int) $song['id']] = true;
                $songApplications[$musicianId][(int) $song['id']] = true;
            }
        }
        foreach ($assignments as $slotId => $assignment) {
            $slot = $slotsById[$slotId];
            $song = $songsById[(int) $slot['song_id']];
            if ($song['is_hidden']) {
                continue;
            }
            $musicianId = (int) $assignment['musician_id'];
            $songLoads[$musicianId][(int) $song['id']] = true;
            $familyLoads[$musicianId]['f' . self::fold($slot['family'])][(int) $song['id']] = true;
        }
        $loads = array_map('count', $songLoads);
        $applicationCounts = array_map('count', $songApplications);

        $familyAverages = [];
        $familyMembers = [];
        foreach (array_keys($familyNames) as $key) {
            $members = [];
            foreach ($familyCounts as $musicianId => $families) {
                if (($families[$key] ?? 0) > 0 && !$musiciansById[$musicianId]['is_organizer']) {
                    $members[] = $musicianId;
                }
            }
            $familyMembers[$key] = $members;
            $familyAverages[$key] = self::mean(array_map(static fn (int $id): int => $loads[$id], $members));
        }

        $musicianReads = [];
        $criticalReads = [];
        foreach ($musicians as $musician) {
            $musicianId = (int) $musician['id'];
            $isOrganizer = (bool) $musician['is_organizer'];
            $load = $loads[$musicianId];
            $appCount = $applicationCounts[$musicianId];
            $counts = $familyCounts[$musicianId];
            $mainKey = null;
            if ($counts !== []) {
                $keys = array_keys($counts);
                usort($keys, static fn (string $a, string $b): int => [-$counts[$a], $a] <=> [-$counts[$b], $b]);
                $mainKey = $keys[0];
            }
            $averagesForMusician = [];
            foreach (array_keys($familySongs[$musicianId]) as $key) {
                if (isset($familyAverages[$key])) {
                    $averagesForMusician[] = $familyAverages[$key];
                }
            }
            $below = !$isOrganizer && $averagesForMusician !== [] && $load < min($averagesForMusician);
            $limit = $musician['suggested_song_limit'] === null ? null : (int) $musician['suggested_song_limit'];
            if ($isOrganizer) {
                $high = false;
            } elseif ($limit !== null) {
                $high = $load > $limit;
            } elseif ($mainKey !== null) {
                $high = $load > 1.5 * ($familyAverages[$mainKey] ?? 0.0) + 1;
            } else {
                $high = false;
            }
            $criticalKind = null;
            if (!$isOrganizer && $appCount && $load === 0) {
                $criticalKind = 'NO_SONGS';
            } elseif (!$isOrganizer && $appCount && $load < min($appCount, self::FLOOR)) {
                $criticalKind = 'BELOW_FLOOR';
            }
            $familyApplications = [];
            foreach ($counts as $key => $count) {
                $familyApplications[$familyNames[$key]] = $count;
            }
            $familyLoadRead = [];
            foreach ($familyLoads[$musicianId] as $key => $songSet) {
                if (isset($familyNames[$key])) {
                    $familyLoadRead[$familyNames[$key]] = count($songSet);
                }
            }
            $musicianReads[] = [
                'id' => $musicianId,
                'full_name' => $musician['full_name'],
                'short_name' => $musician['short_name'],
                'email' => $musician['email'],
                'declared_instruments_raw' => $musician['declared_instruments_raw'],
                'admin_notes' => $musician['admin_notes'],
                'max_songs' => $musician['max_songs'] === null ? null : (int) $musician['max_songs'],
                'suggested_song_limit' => $limit,
                'is_organizer' => $isOrganizer,
                'load' => $load,
                'applications' => $appCount,
                'fill' => $appCount ? (float) ($load / $appCount) : 0.0,
                'family_applications' => (object) $familyApplications,
                'family_loads' => (object) $familyLoadRead,
                'main_family' => $mainKey === null ? null : $familyNames[$mainKey],
                'is_critical' => $criticalKind !== null,
                'critical_kind' => $criticalKind,
                'is_below_family_average' => $below,
                'is_high_load' => $high,
                'general_comment' => $musician['general_comment'],
                'favorite_songs' => $wishes['musician_favorites'][$musicianId] ?? [],
                'song_notes' => $wishes['musician_notes'][$musicianId] ?? [],
            ];
            if ($criticalKind !== null) {
                $options = [];
                foreach ($applicationSlots[$musicianId] as $slotId) {
                    $slot = $slotsById[$slotId];
                    $song = $songsById[(int) $slot['song_id']];
                    if ($song['is_hidden']) {
                        continue;
                    }
                    $assignment = $assignments[$slotId] ?? null;
                    $assigned = $assignment === null ? null : $musiciansById[(int) $assignment['musician_id']];
                    $options[] = [
                        'slot_id' => $slotId,
                        'slot_name' => $slot['display_name'],
                        'song_id' => (int) $song['id'],
                        'song_title' => $song['title'],
                        'assigned_musician_id' => $assigned === null ? null : (int) $assigned['id'],
                        'assigned_musician_name' => $assigned['full_name'] ?? null,
                        'is_locked' => $assignment !== null && (bool) $assignment['is_locked'],
                    ];
                }
                $criticalReads[] = ['musician_id' => $musicianId, 'kind' => $criticalKind, 'options' => $options];
            }
        }

        $familyAnalytics = [];
        foreach ($familyNames as $key => $name) {
            $distribution = [];
            foreach ($familyMembers[$key] as $musicianId) {
                $distribution[$loads[$musicianId]] = ($distribution[$loads[$musicianId]] ?? 0) + 1;
            }
            ksort($distribution);
            $familyAnalytics[] = [
                'family' => $name,
                'average_load' => $familyAverages[$key],
                'musician_count' => count($familyMembers[$key]),
                'load_distribution' => (object) $distribution,
            ];
        }

        $extraBySlot = [];
        $extraSuggestions = [];
        foreach ($songs as $song) {
            if ($song['is_hidden']) {
                continue;
            }
            foreach ($slotsBySong[(int) $song['id']] as $slot) {
                if (isset($assignments[(int) $slot['id']])) {
                    continue;
                }
                $groups = $this->suggestionGroups($slot, $song, $musiciansById, $slotsById, $songsById, $applicationsBySlot, $assignments, $loads, $familyAverages);
                $extraBySlot[(int) $slot['id']] = $groups;
                $extraSuggestions[] = ['slot_id' => (int) $slot['id'], 'groups' => $groups];
            }
        }

        $algorithm = AlgorithmService::engine(fn (): array => Engine::run((new AlgorithmService($this->db))->load($confetturaId)));
        $slotsToDecide = array_map(static fn (array $decision): array => [
            'slot_id' => (int) $decision['slot_id'],
            'kind' => $decision['kind'],
            'candidates' => array_map('intval', $decision['candidates']),
        ], $algorithm['slots_to_decide']);

        $active = [];
        foreach ($songs as $song) {
            if (!$song['is_hidden']) {
                $active[] = $stats[(int) $song['id']];
            }
        }
        $countWhere = static fn (callable $test): int => count(array_filter($active, $test));
        $complete = $countWhere(static fn (array $s): bool => $s['status'] === 'complete');
        $songSummary = [
            'total' => count($songs),
            'complete' => $complete,
            'complete_percentage' => $active === [] ? 0.0 : (float) ($complete / count($active) * 100),
            'almost_complete' => $countWhere(static fn (array $s): bool => $s['status'] === 'almost_complete'),
            'missing_one' => $countWhere(static fn (array $s): bool => count($s['missing']) === 1),
            'missing_two' => $countWhere(static fn (array $s): bool => count($s['missing']) === 2),
            'without_voice' => $countWhere(static fn (array $s): bool => array_filter($s['missing'], static fn (array $slot): bool => (bool) $slot['is_vocal']) !== []),
            'incomplete' => $countWhere(static fn (array $s): bool => $s['status'] === 'incomplete'),
            'hidden' => count(array_filter($songs, static fn (array $song): bool => (bool) $song['is_hidden'])),
            'published_snapshots' => $publishedCount,
        ];

        $songReads = [];
        foreach ($songs as $song) {
            $songStats = $stats[(int) $song['id']];
            $slotReads = [];
            foreach ($slotsBySong[(int) $song['id']] as $slot) {
                $slotId = (int) $slot['id'];
                $assignment = $assignments[$slotId] ?? null;
                $assigned = $assignment === null ? null : $musiciansById[(int) $assignment['musician_id']];
                $slotReads[] = [
                    'id' => $slotId,
                    'display_name' => $slot['display_name'],
                    'family' => $slot['family'],
                    'is_vocal' => (bool) $slot['is_vocal'],
                    'is_required' => (bool) $slot['is_required'],
                    'admin_notes' => $slot['admin_notes'],
                    'position' => (int) $slot['position'],
                    'assignment' => $assignment === null ? null : [
                        'id' => (int) $assignment['id'],
                        'musician_id' => (int) $assigned['id'],
                        'musician_name' => $assigned['full_name'],
                        'is_locked' => (bool) $assignment['is_locked'],
                        'reason' => $assignment['reason'],
                    ],
                    'candidates' => array_map(static fn (int $id): array => [
                        'musician_id' => $id,
                        'musician_name' => $musiciansById[$id]['full_name'],
                    ], $applicationsBySlot[$slotId]),
                    'extra_suggestions' => $extraBySlot[$slotId] ?? [],
                ];
            }
            $songReads[] = [
                'id' => (int) $song['id'],
                'title' => $song['title'],
                'position' => (int) $song['position'],
                'status' => $songStats['status'],
                'missing_voice' => array_filter($songStats['missing'], static fn (array $slot): bool => (bool) $slot['is_vocal']) !== [],
                'is_admin_validated' => (bool) $song['is_admin_validated'],
                'tonality' => $song['tonality'],
                'public_notes' => $song['public_notes'],
                'admin_notes' => $song['admin_notes'],
                'missing_required_slots' => count($songStats['missing']),
                'required_slots' => $songStats['required'],
                'covered_required_slots' => $songStats['covered'],
                'fans' => $wishes['fans'][(int) $song['id']] ?? [],
                'voter_notes' => $wishes['notes'][(int) $song['id']] ?? [],
                'slots' => $slotReads,
            ];
        }

        $regular = array_values(array_filter($musicianReads, static fn (array $m): bool => !$m['is_organizer']));
        $countMusicians = static fn (callable $test): int => count(array_filter($regular, $test));

        return [
            'confettura' => [
                'id' => (int) $confettura['id'],
                'name' => $confettura['name'],
                'event_date' => $confettura['event_date'],
                'form_url' => $confettura['form_url'],
                'is_public_current' => (bool) $confettura['is_public_current'],
            ],
            'songs' => $songReads,
            'musicians' => $musicianReads,
            'song_summary' => $songSummary,
            'musician_summary' => [
                'total' => count($regular),
                'with_assignments' => $countMusicians(static fn (array $m): bool => $m['load'] > 0),
                'without_assignments' => $countMusicians(static fn (array $m): bool => $m['load'] === 0),
                'with_one_song' => $countMusicians(static fn (array $m): bool => $m['load'] === 1),
                'critical' => $countMusicians(static fn (array $m): bool => $m['is_critical']),
                'below_family_average' => $countMusicians(static fn (array $m): bool => $m['is_below_family_average']),
                'high_load' => $countMusicians(static fn (array $m): bool => $m['is_high_load']),
            ],
            'family_analytics' => $familyAnalytics,
            'slots_to_decide' => $slotsToDecide,
            'critical' => $criticalReads,
            'extra_suggestions' => $extraSuggestions,
            'proposals' => $this->pendingProposals($confetturaId, $wishes),
        ];
    }

    /**
     * Proposte extra senza assegnare né salvare nulla (EXT-1–EXT-3).
     *
     * @return list<array<string, mixed>>
     */
    private function suggestionGroups(array $target, array $song, array $musicians, array $slotsById, array $songsById, array $applicationsBySlot, array $assignments, array $loads, array $familyAverages): array
    {
        $familyKey = 'f' . self::fold($target['family']);
        $average = $familyAverages[$familyKey] ?? 0.0;
        $assignedNonvocal = [];
        foreach ($assignments as $slotId => $assignment) {
            $slot = $slotsById[$slotId];
            if ((int) $slot['song_id'] === (int) $song['id'] && !$slot['is_vocal']) {
                $assignedNonvocal[(int) $assignment['musician_id']] = true;
            }
        }
        $candidates = [];
        foreach ($applicationsBySlot as $slotId => $musicianIds) {
            $source = $slotsById[$slotId];
            if ('f' . self::fold($source['family']) !== $familyKey
                || (int) $source['song_id'] === (int) $song['id']
                || $songsById[(int) $source['song_id']]['is_hidden']) {
                continue;
            }
            foreach ($musicianIds as $musicianId) {
                if (isset($assignments[(int) $target['id']]) || (!$target['is_vocal'] && isset($assignedNonvocal[$musicianId]))) {
                    continue;
                }
                $candidates[$musicianId] = $musicians[$musicianId];
            }
        }
        // 01 §6: senza affidabilità si ordina solo per carico rispetto alla media.
        $grouped = [];
        foreach ($candidates as $musicianId => $musician) {
            $load = $loads[$musicianId];
            $delta = $load - $average;
            $limit = $musician['suggested_song_limit'];
            $grouped[(string) $delta][] = [
                'musician_id' => $musicianId,
                'musician_name' => $musician['full_name'],
                'load' => $load,
                'family_average_load' => $average,
                'load_delta' => (float) $delta,
                'warning' => $load > $average || ($limit !== null && $load > (int) $limit),
            ];
        }
        $deltas = array_map(static fn (array $group): float => $group[0]['load_delta'], $grouped);
        asort($deltas);
        $result = [];
        foreach (array_keys($deltas) as $key) {
            $group = $grouped[$key];
            usort($group, static fn (array $a, array $b): int => [self::fold($a['musician_name']), $a['musician_name']] <=> [self::fold($b['musician_name']), $b['musician_name']]);
            $result[] = ['load_delta' => $group[0]['load_delta'], 'candidates' => $group];
        }

        return $result;
    }

    /**
     * «Ci tengo» e note degli utenti, per brano e per musicista: solo admin.
     *
     * @return array{fans: array<int, list<array<string, mixed>>>, notes: array<int, list<array<string, mixed>>>, musician_favorites: array<int, list<string>>, musician_notes: array<int, list<array<string, mixed>>>}
     */
    private function voterWishes(int $confetturaId): array
    {
        $wishes = ['fans' => [], 'notes' => [], 'musician_favorites' => [], 'musician_notes' => []];
        $rows = $this->db->all(
            'SELECT s.id AS song_id, s.title, m.id AS musician_id, m.full_name FROM musician_favorite_songs f
             JOIN songs s ON s.id = f.song_id JOIN musicians m ON m.id = f.musician_id
             WHERE s.confettura_id = ? ORDER BY s.position, s.id, f.id',
            [$confetturaId],
        );
        foreach ($rows as $row) {
            $musicianId = (int) $row['musician_id'];
            $wishes['fans'][(int) $row['song_id']][] = ['musician_id' => $musicianId, 'musician_name' => $row['full_name']];
            $wishes['musician_favorites'][$musicianId][] = $row['title'];
        }
        $rows = $this->db->all(
            'SELECT s.id AS song_id, s.title, m.id AS musician_id, m.full_name, c.text FROM application_comments c
             JOIN songs s ON s.id = c.song_id JOIN musicians m ON m.id = c.musician_id
             WHERE s.confettura_id = ? ORDER BY s.position, s.id, c.id',
            [$confetturaId],
        );
        foreach ($rows as $row) {
            if (trim($row['text']) === '') {
                continue;
            }
            $musicianId = (int) $row['musician_id'];
            $songId = (int) $row['song_id'];
            $wishes['notes'][$songId][] = ['musician_id' => $musicianId, 'musician_name' => $row['full_name'], 'text' => $row['text']];
            $wishes['musician_notes'][$musicianId][] = ['song_id' => $songId, 'song_title' => $row['title'], 'text' => $row['text']];
        }

        return $wishes;
    }

    /**
     * Canzoni proposte in attesa di decisione (06 §11.3).
     *
     * @param array<string, array<int, list<mixed>>> $wishes
     * @return list<array<string, mixed>>
     */
    private function pendingProposals(int $confetturaId, array $wishes): array
    {
        $songs = $this->db->all("SELECT * FROM songs WHERE confettura_id = ? AND proposal_status = 'pending' ORDER BY created_at, id", [$confetturaId]);
        if ($songs === []) {
            return [];
        }
        $songIds = array_map(static fn (array $s): int => (int) $s['id'], $songs);
        $slots = $this->db->all('SELECT * FROM instrument_slots WHERE song_id IN ' . Db::in($songIds) . ' ORDER BY position, id', $songIds);
        $names = [];
        foreach ($this->db->all('SELECT id, full_name FROM musicians WHERE confettura_id = ?', [$confetturaId]) as $row) {
            $names[(int) $row['id']] = $row['full_name'];
        }
        $candidates = [];
        if ($slots !== []) {
            $slotIds = array_map(static fn (array $s): int => (int) $s['id'], $slots);
            foreach ($this->db->all('SELECT instrument_slot_id, musician_id FROM applications WHERE instrument_slot_id IN ' . Db::in($slotIds), $slotIds) as $row) {
                $candidates[(int) $row['instrument_slot_id']][] = $names[(int) $row['musician_id']];
            }
        }
        $slotsBySong = [];
        foreach ($slots as $slot) {
            $list = $candidates[(int) $slot['id']] ?? [];
            $list = Engine::sortStable($list, static fn (string $a, string $b): int => strcmp(self::fold($a), self::fold($b)));
            $slotsBySong[(int) $slot['song_id']][] = [
                'id' => (int) $slot['id'],
                'display_name' => $slot['display_name'],
                'family' => $slot['family'],
                'candidates' => $list,
            ];
        }

        return array_map(static fn (array $song): array => [
            'id' => (int) $song['id'],
            'title' => $song['title'],
            'link' => $song['link'],
            'public_notes' => $song['public_notes'],
            'proposed_by' => $names[(int) ($song['proposed_by_musician_id'] ?? 0)] ?? null,
            'created_at' => Dt::iso($song['created_at'], true),
            'fans' => $wishes['fans'][(int) $song['id']] ?? [],
            'voter_notes' => $wishes['notes'][(int) $song['id']] ?? [],
            'slots' => $slotsBySong[(int) $song['id']] ?? [],
        ], $songs);
    }
}
