<?php

declare(strict_types=1);

namespace App\Domain;

use App\Http\HttpError;
use App\Support\Clock;
use App\Support\Db;

/** Canzoni proposte dagli utenti (services/song_proposals.py, docs/06 §11.3). */
final class SongProposals
{
    public function __construct(private readonly Db $db)
    {
    }

    /**
     * @param array<string, mixed> $musician
     * @param list<array{id: ?int, display_name: string, family: ?string, i_play: bool}> $slots
     */
    private function syncSlots(int $songId, array $musician, array $slots): void
    {
        $existing = [];
        foreach ($this->db->all('SELECT * FROM instrument_slots WHERE song_id = ?', [$songId]) as $slot) {
            $existing[(int) $slot['id']] = $slot;
        }
        foreach ($slots as $item) {
            if ($item['id'] !== null && !isset($existing[$item['id']])) {
                throw new HttpError(409, 'Uno degli strumenti non appartiene a questa proposta.');
            }
        }
        $keep = array_flip(array_filter(array_column($slots, 'id'), static fn ($id): bool => $id !== null));
        $removed = array_values(array_filter(array_keys($existing), static fn (int $id): bool => !isset($keep[$id])));
        if ($removed !== []) {
            // 06 §11.3: togliere uno strumento cancella anche le candidature.
            $this->db->exec('DELETE FROM instrument_slots WHERE id IN ' . Db::in($removed), $removed);
        }
        $mine = array_flip(array_map('intval', $this->db->column('SELECT instrument_slot_id FROM applications WHERE musician_id = ?', [$musician['id']])));
        foreach ($slots as $position => $item) {
            $family = SlotFamilies::for($item['display_name'], $item['family']);
            if ($item['id'] === null) {
                $slotId = $this->db->insert('instrument_slots', [
                    'song_id' => $songId, 'display_name' => $item['display_name'], 'family' => $family['family'],
                    'is_vocal' => $family['is_vocal'], 'is_required' => true, 'position' => $position, 'admin_notes' => '',
                ]);
            } else {
                $slotId = $item['id'];
                $this->db->update('instrument_slots', $slotId, [
                    'display_name' => $item['display_name'], 'family' => $family['family'], 'is_vocal' => $family['is_vocal'], 'position' => $position,
                ]);
            }
            if ($item['i_play'] && !isset($mine[$slotId])) {
                $this->db->insert('applications', ['musician_id' => $musician['id'], 'instrument_slot_id' => $slotId, 'source' => 'form', 'created_at' => Clock::nowUtc()]);
            } elseif (!$item['i_play'] && isset($mine[$slotId])) {
                $this->db->exec('DELETE FROM applications WHERE musician_id = ? AND instrument_slot_id = ?', [$musician['id'], $slotId]);
            }
        }
    }

    /** @param array<string, mixed> $musician @param array<string, mixed> $data */
    public function create(int $confetturaId, array $musician, array $data): int
    {
        $last = $this->db->value('SELECT MAX(position) FROM songs WHERE confettura_id = ?', [$confetturaId]);
        $songId = $this->db->insert('songs', [
            'confettura_id' => $confetturaId, 'title' => $data['title'], 'position' => ($last === null ? -1 : (int) $last) + 1,
            'public_notes' => $data['note'], 'admin_notes' => '', 'almost_rule' => 'auto', 'is_hidden' => false,
            'is_admin_validated' => false, 'proposal_status' => 'pending', 'proposed_by_musician_id' => $musician['id'],
            'link' => $data['link'], 'created_at' => Clock::nowUtc(), 'updated_at' => Clock::nowUtc(),
        ]);
        $this->syncSlots($songId, $musician, $data['slots']);

        return $songId;
    }

    /** @param array<string, mixed>|null $musician @return array<string, mixed> */
    private function ownPending(int $songId, ?array $musician): array
    {
        $song = $this->db->one('SELECT * FROM songs WHERE id = ?', [$songId]);
        if ($song === null || $song['proposal_status'] === null) {
            throw new HttpError(404, 'Proposta non trovata.');
        }
        if ($musician === null || (int) $song['proposed_by_musician_id'] !== (int) $musician['id']) {
            throw new HttpError(403, 'Puoi modificare solo le canzoni proposte da te.');
        }
        if ($song['proposal_status'] !== 'pending') {
            throw new HttpError(409, "L'admin ha già deciso su questa proposta.");
        }

        return $song;
    }

    /** @param array<string, mixed>|null $musician @param array<string, mixed> $data */
    public function update(int $songId, ?array $musician, array $data): void
    {
        $this->ownPending($songId, $musician);
        $this->db->update('songs', $songId, ['title' => $data['title'], 'link' => $data['link'], 'public_notes' => $data['note']]);
        $this->syncSlots($songId, $musician, $data['slots']);
    }

    /** @param array<string, mixed>|null $musician */
    public function delete(int $songId, ?array $musician): void
    {
        $this->ownPending($songId, $musician);
        $this->db->exec('DELETE FROM songs WHERE id = ?', [$songId]);
    }

    /** @return array<string, mixed> */
    private function pending(int $songId): array
    {
        $song = $this->db->one('SELECT * FROM songs WHERE id = ?', [$songId]);
        if ($song === null || $song['proposal_status'] === null) {
            throw new HttpError(404, 'Proposta non trovata.');
        }
        if ($song['proposal_status'] !== 'pending') {
            throw new HttpError(409, 'Su questa proposta è già stato deciso.');
        }

        return $song;
    }

    /** Diventa un brano ufficiale in fondo alla scaletta, con le candidature. */
    public function accept(int $songId): void
    {
        $song = $this->pending($songId);
        $last = $this->db->value(
            "SELECT MAX(position) FROM songs WHERE confettura_id = ? AND (proposal_status IS NULL OR proposal_status = 'accepted')",
            [$song['confettura_id']],
        );
        $this->db->update('songs', $songId, ['position' => ($last === null ? -1 : (int) $last) + 1, 'proposal_status' => 'accepted']);
    }

    /**
     * Sparisce per gli utenti; le candidature vengono cancellate.
     *
     * Il motivo va in `admin_notes`, sempre vuoto finché la proposta è in
     * attesa: così il database online non cambia struttura.
     */
    public function reject(int $songId, string $reason = ''): void
    {
        $this->pending($songId);
        $this->db->transaction(function () use ($songId, $reason): void {
            $this->db->exec('DELETE a FROM applications a JOIN instrument_slots sl ON sl.id = a.instrument_slot_id WHERE sl.song_id = ?', [$songId]);
            // Un «Ci tengo» su una canzone rifiutata non deve occupare uno dei 4 posti.
            $this->db->exec('DELETE FROM musician_favorite_songs WHERE song_id = ?', [$songId]);
            $this->db->update('songs', $songId, ['proposal_status' => 'rejected', 'admin_notes' => trim($reason)]);
        });
    }
}
