<?php

declare(strict_types=1);

namespace App\Domain;

use App\Http\HttpError;
use App\Support\Clock;
use App\Support\Db;
use App\Support\Dt;

/** Snapshot pubblicati, immutabili e senza dati privati (services/publishing.py). */
final class Publishing
{
    public const SCHEMA_VERSION = 1;

    public function __construct(private readonly Db $db)
    {
    }

    /** @return array<string, mixed> */
    public function create(int $confetturaId, string $kind): array
    {
        $confettura = $this->db->one('SELECT * FROM confetture WHERE id = ?', [$confetturaId]);
        if ($confettura === null) {
            throw new HttpError(404, 'Confettura non trovata.');
        }
        $content = $this->content($confettura);
        $id = $this->db->insert('published_snapshots', [
            'confettura_id' => $confetturaId,
            'kind' => $kind,
            'schema_version' => self::SCHEMA_VERSION,
            'snapshot_json' => json_encode($content, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES | JSON_THROW_ON_ERROR),
            'published_at' => Clock::nowUtc(),
        ]);

        return self::read($this->db->one('SELECT * FROM published_snapshots WHERE id = ?', [$id]));
    }

    /** @return list<array<string, mixed>> */
    public function list(int $confetturaId): array
    {
        if ($this->db->value('SELECT id FROM confetture WHERE id = ?', [$confetturaId]) === null) {
            throw new HttpError(404, 'Confettura non trovata.');
        }
        $rows = $this->db->all(
            'SELECT * FROM published_snapshots WHERE confettura_id = ? ORDER BY published_at DESC, id DESC',
            [$confetturaId],
        );

        return array_map(self::read(...), $rows);
    }

    /** @return array<string, mixed>|null */
    public function latest(int $confetturaId): ?array
    {
        return $this->db->one(
            'SELECT * FROM published_snapshots WHERE confettura_id = ? ORDER BY published_at DESC, id DESC LIMIT 1',
            [$confetturaId],
        );
    }

    /** @param array<string, mixed> $row @return array<string, mixed> */
    public static function read(array $row): array
    {
        if (!in_array($row['kind'], ['provisional', 'official'], true)) {
            throw new \UnexpectedValueException('Tipo di snapshot non valido nel database.');
        }

        return [
            'id' => (int) $row['id'],
            'kind' => $row['kind'],
            'schema_version' => (int) $row['schema_version'],
            'published_at' => Dt::iso($row['published_at'], true),
            'snapshot' => self::decodeContent($row['snapshot_json']),
        ];
    }

    /**
     * Legge il JSON salvato con i valori predefiniti dei campi aggiunti dopo
     * (PublishedSnapshotContentRead).
     *
     * @return array<string, mixed>
     */
    public static function decodeContent(string $json): array
    {
        $data = json_decode($json, true, 512, JSON_THROW_ON_ERROR);

        return [
            'confettura_name' => $data['confettura_name'],
            'event_date' => $data['event_date'],
            'songs' => array_map(static fn (array $song): array => [
                'position' => $song['position'],
                'title' => $song['title'],
                'tonality' => $song['tonality'],
                'public_notes' => $song['public_notes'],
                'slots' => array_map(static fn (array $slot): array => [
                    'name' => $slot['name'],
                    'assignee' => $slot['assignee'],
                    'assignee_id' => $slot['assignee_id'] ?? null,
                    'assignee_short_name' => $slot['assignee_short_name'] ?? null,
                    'state' => $slot['state'],
                ], $song['slots']),
            ], $data['songs']),
        ];
    }

    /** @param array<string, mixed> $confettura @return array<string, mixed> */
    private function content(array $confettura): array
    {
        $songs = $this->db->all(
            "SELECT * FROM songs WHERE confettura_id = ? AND is_hidden = false
               AND (proposal_status IS NULL OR proposal_status = 'accepted')
             ORDER BY position, id",
            [$confettura['id']],
        );
        $songIds = array_map(static fn (array $s): int => (int) $s['id'], $songs);
        $slots = $songIds === [] ? [] : $this->db->all(
            'SELECT * FROM instrument_slots WHERE song_id IN ' . Db::in($songIds) . ' ORDER BY song_id, position, id',
            $songIds,
        );
        $slotIds = array_map(static fn (array $s): int => (int) $s['id'], $slots);
        $assignments = [];
        if ($slotIds !== []) {
            $rows = $this->db->all(
                'SELECT a.instrument_slot_id, m.id AS musician_id, m.full_name, m.short_name, a.is_locked
                 FROM assignments a JOIN musicians m ON m.id = a.musician_id
                 WHERE a.instrument_slot_id IN ' . Db::in($slotIds),
                $slotIds,
            );
            foreach ($rows as $row) {
                $assignments[(int) $row['instrument_slot_id']] = $row;
            }
        }
        $bySong = [];
        foreach ($slots as $slot) {
            $bySong[(int) $slot['song_id']][] = $slot;
        }

        return [
            'confettura_name' => $confettura['name'],
            'event_date' => $confettura['event_date'],
            'songs' => array_map(fn (array $song): array => [
                'position' => (int) $song['position'],
                'title' => $song['title'],
                'tonality' => $song['tonality'],
                'public_notes' => $song['public_notes'],
                'slots' => array_map(static function (array $slot) use ($assignments): array {
                    $assignment = $assignments[(int) $slot['id']] ?? null;

                    return [
                        'name' => $slot['display_name'],
                        'assignee' => $assignment['full_name'] ?? null,
                        'assignee_id' => $assignment === null ? null : (int) $assignment['musician_id'],
                        'assignee_short_name' => $assignment['short_name'] ?? null,
                        'state' => $assignment === null ? 'open' : ($assignment['is_locked'] ? 'locked' : 'tentative'),
                    ];
                }, $bySong[(int) $song['id']] ?? []),
            ], $songs),
        ];
    }
}
