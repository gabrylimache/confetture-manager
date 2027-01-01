<?php

declare(strict_types=1);

namespace App\Domain;

use App\Support\Clock;
use App\Support\Db;
use App\Support\Dt;

/** Notifiche per l'admin: voti e aggiunte degli utenti (services/notifications.py). */
final class Notifications
{
    public const READ_HISTORY_LIMIT = 50;
    private const PREVIEW = 140;

    public function __construct(private readonly Db $db)
    {
    }

    public static function preview(string $text): string
    {
        $text = implode(' ', preg_split('/\s+/u', trim($text), -1, PREG_SPLIT_NO_EMPTY) ?: []);

        return mb_strlen($text) <= self::PREVIEW ? $text : mb_substr($text, 0, self::PREVIEW - 1) . '…';
    }

    /** Come json.dumps(ensure_ascii=False) di Python. @param list<string> $details */
    private static function encode(array $details): string
    {
        return json_encode($details, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES | JSON_THROW_ON_ERROR);
    }

    /**
     * Notifica di un invio del form; nessuna se non è cambiato nulla.
     *
     * @param array<string, mixed> $musician
     * @param array{first_vote: bool, slot_ids: list<int>, notes: array<int, string>, favorite_song_ids: list<int>,
     *              declared: list<string>, general_comment: string, max_songs_changed: bool, max_songs: ?int} $changes
     */
    public function recordBallot(array $musician, array $changes): ?int
    {
        $songIds = array_fill_keys([...array_keys($changes['notes']), ...$changes['favorite_song_ids']], true);
        $slots = $changes['slot_ids'] === [] ? [] : $this->db->all(
            'SELECT * FROM instrument_slots WHERE id IN ' . Db::in($changes['slot_ids']) . ' ORDER BY position, id',
            $changes['slot_ids'],
        );
        foreach ($slots as $slot) {
            $songIds[(int) $slot['song_id']] = true;
        }
        $songs = [];
        if ($songIds !== []) {
            $ids = array_keys($songIds);
            foreach ($this->db->all('SELECT id, title, position FROM songs WHERE id IN ' . Db::in($ids), $ids) as $song) {
                $songs[(int) $song['id']] = $song;
            }
        }
        $order = static fn (int $a, int $b): int => [(int) $songs[$a]['position'], $a] <=> [(int) $songs[$b]['position'], $b];

        $details = [];
        if ($slots !== []) {
            $bySong = [];
            foreach ($slots as $slot) {
                $bySong[(int) $slot['song_id']][] = $slot['display_name'];
            }
            $keys = array_keys($bySong);
            usort($keys, $order);
            foreach ($keys as $songId) {
                $details[] = implode(', ', $bySong[$songId]) . " in «{$songs[$songId]['title']}»";
            }
        }
        if ($changes['favorite_song_ids'] !== []) {
            $favorites = $changes['favorite_song_ids'];
            usort($favorites, $order);
            $details[] = 'Ci tengo: ' . implode(', ', array_map(static fn (int $id): string => "«{$songs[$id]['title']}»", $favorites));
        }
        $noteIds = array_keys($changes['notes']);
        usort($noteIds, $order);
        foreach ($noteIds as $songId) {
            $details[] = "Nota su «{$songs[$songId]['title']}»: " . self::preview($changes['notes'][$songId]);
        }
        if ($changes['declared'] !== []) {
            $details[] = 'Suona: ' . implode(', ', $changes['declared']);
        }
        if ($changes['max_songs_changed']) {
            $details[] = $changes['max_songs'] ? "Massimo brani: {$changes['max_songs']}" : 'Massimo brani tolto';
        }
        if ($changes['general_comment'] !== '') {
            $details[] = 'Commento: ' . self::preview($changes['general_comment']);
        }
        if ($details === [] && !$changes['first_vote']) {
            return null;
        }
        $id = $this->db->insert('admin_notifications', [
            'confettura_id' => $musician['confettura_id'], 'musician_id' => $musician['id'],
            'kind' => $changes['first_vote'] ? 'first_vote' : 'addition', 'details' => self::encode($details),
            'created_at' => Clock::nowUtc(),
        ]);
        $ids = array_keys($songIds);
        sort($ids);
        foreach ($ids as $songId) {
            $this->db->insert('admin_notification_songs', ['notification_id' => $id, 'song_id' => $songId]);
        }

        return $id;
    }

    /** Nuova canzone proposta da un utente (06 §11.3). @param array<string, mixed> $musician */
    public function recordProposal(array $musician, int $songId): void
    {
        $song = $this->db->one('SELECT * FROM songs WHERE id = ?', [$songId]);
        $names = $this->db->column('SELECT display_name FROM instrument_slots WHERE song_id = ? ORDER BY position, id', [$songId]);
        $details = ["«{$song['title']}»"];
        if ($names !== []) {
            $details[] = 'Strumenti: ' . implode(', ', $names);
        }
        if ($song['link']) {
            $details[] = "Link: {$song['link']}";
        }
        if ($song['public_notes'] !== '') {
            $details[] = 'Nota: ' . self::preview($song['public_notes']);
        }
        $id = $this->db->insert('admin_notifications', [
            'confettura_id' => $song['confettura_id'], 'musician_id' => $musician['id'], 'kind' => 'song_proposal',
            'details' => self::encode($details), 'created_at' => Clock::nowUtc(),
        ]);
        $this->db->insert('admin_notification_songs', ['notification_id' => $id, 'song_id' => $songId]);
    }

    /** Tutte le notifiche da leggere più le ultime già lette, recenti prima. @return array<string, mixed> */
    public function list(): array
    {
        $base = 'SELECT n.*, c.name AS confettura_name, m.full_name AS musician_name FROM admin_notifications n
                 JOIN confetture c ON c.id = n.confettura_id JOIN musicians m ON m.id = n.musician_id';
        $order = ' ORDER BY n.created_at DESC, n.id DESC';
        $unread = $this->db->all($base . ' WHERE n.read_at IS NULL' . $order);
        $read = $this->db->all($base . ' WHERE n.read_at IS NOT NULL' . $order . ' LIMIT ' . self::READ_HISTORY_LIMIT);
        $rows = [...$unread, ...$read];
        $ids = array_map(static fn (array $row): int => (int) $row['id'], $rows);
        $songs = [];
        $unreadSongs = [];
        if ($ids !== []) {
            foreach ($this->db->all('SELECT notification_id, song_id, read_at FROM admin_notification_songs WHERE notification_id IN ' . Db::in($ids), $ids) as $link) {
                $songs[(int) $link['notification_id']][] = (int) $link['song_id'];
                if ($link['read_at'] === null) {
                    $unreadSongs[(int) $link['notification_id']][] = (int) $link['song_id'];
                }
            }
        }
        $sorted = static function (array $values): array {
            sort($values);

            return $values;
        };

        return [
            'unread_count' => count($unread),
            'items' => array_map(static fn (array $row): array => [
                'id' => (int) $row['id'],
                'confettura_id' => (int) $row['confettura_id'],
                'confettura_name' => $row['confettura_name'],
                'musician_name' => $row['musician_name'],
                'kind' => $row['kind'],
                'details' => json_decode($row['details'], true),
                'song_ids' => $sorted($songs[(int) $row['id']] ?? []),
                'unread_song_ids' => $row['read_at'] === null ? $sorted($unreadSongs[(int) $row['id']] ?? []) : [],
                'created_at' => Dt::iso($row['created_at'], true),
                'read_at' => Dt::iso($row['read_at'], true),
            ], $rows),
        ];
    }

    /**
     * Segna come lette le notifiche scelte; restituisce quante sono cambiate.
     * Con `song_id` si segna visto solo quel brano: la notifica diventa letta
     * quando tutti i suoi brani sono stati visti.
     *
     * @param list<int> $notificationIds
     */
    public function markRead(array $notificationIds, ?int $songId, ?int $confetturaId, bool $everything): int
    {
        $now = Clock::nowUtc();
        if ($songId !== null && !($everything || $notificationIds !== [] || $confetturaId !== null)) {
            return $this->db->transaction(function () use ($songId, $now): int {
                $this->db->exec(
                    'UPDATE admin_notification_songs SET read_at = ? WHERE song_id = ? AND read_at IS NULL
                     AND notification_id IN (SELECT id FROM admin_notifications WHERE read_at IS NULL)',
                    [$now, $songId],
                );

                return $this->db->exec(
                    'UPDATE admin_notifications SET read_at = ? WHERE read_at IS NULL
                     AND id IN (SELECT notification_id FROM admin_notification_songs WHERE song_id = ?)
                     AND id NOT IN (SELECT notification_id FROM admin_notification_songs WHERE read_at IS NULL)',
                    [$now, $songId],
                );
            });
        }
        $sql = 'SELECT id FROM admin_notifications WHERE read_at IS NULL';
        $params = [];
        if (!$everything) {
            if ($notificationIds === [] && $confetturaId === null) {
                return 0;
            }
            if ($notificationIds !== []) {
                $sql .= ' AND id IN ' . Db::in($notificationIds);
                $params = $notificationIds;
            }
            if ($confetturaId !== null) {
                $sql .= ' AND confettura_id = ?';
                $params[] = $confetturaId;
            }
        }
        $ids = $this->db->column($sql, $params);
        if ($ids === []) {
            return 0;
        }

        return $this->db->transaction(function () use ($ids, $now): int {
            $this->db->exec('UPDATE admin_notifications SET read_at = ? WHERE id IN ' . Db::in($ids), [$now, ...$ids]);
            $this->db->exec('UPDATE admin_notification_songs SET read_at = ? WHERE read_at IS NULL AND notification_id IN ' . Db::in($ids), [$now, ...$ids]);

            return count($ids);
        });
    }
}
