<?php

declare(strict_types=1);

namespace App\Domain;

use App\Http\HttpError;
use App\Support\Db;
use App\Support\Dt;
use App\Support\Py;

/** Export e ripristino di una Confettura completa (services/json_backup.py, BKP-1–BKP-4). */
final class JsonBackup
{
    public const SCHEMA_VERSION = 1;
    public const APP_VERSION = '0.1.0';

    public function __construct(private readonly Db $db)
    {
    }

    /** @return array<string, mixed> */
    public function export(int $confetturaId): array
    {
        $confettura = $this->db->one('SELECT * FROM confetture WHERE id = ?', [$confetturaId]);
        if ($confettura === null) {
            throw new HttpError(404, 'Confettura non trovata.');
        }
        $import = $this->db->one('SELECT * FROM imports WHERE confettura_id = ?', [$confetturaId]);
        $songs = $this->db->all('SELECT * FROM songs WHERE confettura_id = ? ORDER BY position, id', [$confetturaId]);
        $musicians = $this->db->all('SELECT * FROM musicians WHERE confettura_id = ? ORDER BY id', [$confetturaId]);
        $songIds = array_map(static fn (array $r): int => (int) $r['id'], $songs);
        $musicianIds = array_map(static fn (array $r): int => (int) $r['id'], $musicians);
        $slots = $songIds === [] ? [] : $this->db->all('SELECT * FROM instrument_slots WHERE song_id IN ' . Db::in($songIds) . ' ORDER BY song_id, position, id', $songIds);
        $slotIds = array_map(static fn (array $r): int => (int) $r['id'], $slots);
        $related = function (string $table, string $first, array $firstIds, string $second, array $secondIds): array {
            return $this->db->all(
                "SELECT * FROM $table WHERE $first IN " . Db::in($firstIds) . " AND $second IN " . Db::in($secondIds) . ' ORDER BY id',
                [...$firstIds, ...$secondIds],
            );
        };
        $int = static fn (mixed $v): ?int => $v === null ? null : (int) $v;
        $dt = static fn (?string $v): ?string => Dt::iso($v);

        return [
            'schema_version' => self::SCHEMA_VERSION,
            'app_version' => self::APP_VERSION,
            'confettura' => [
                'id' => (int) $confettura['id'], 'name' => $confettura['name'], 'event_date' => $confettura['event_date'],
                'form_url' => $confettura['form_url'], 'playlist_url' => $confettura['playlist_url'],
                'is_public_current' => (bool) $confettura['is_public_current'], 'voting_open' => (bool) $confettura['voting_open'],
                'created_at' => $dt($confettura['created_at']), 'updated_at' => $dt($confettura['updated_at']),
            ],
            'imports' => $import === null ? [] : [[
                'id' => (int) $import['id'], 'form_structure_json' => $import['form_structure_json'],
                'structure_imported_at' => $dt($import['structure_imported_at']), 'csv_filename' => $import['csv_filename'],
                'csv_sha256' => $import['csv_sha256'], 'original_csv_text' => $import['original_csv_text'],
                'working_csv_text' => $import['working_csv_text'], 'mapping_json' => $import['mapping_json'],
                'csv_imported_at' => $dt($import['csv_imported_at']), 'validated_at' => $dt($import['validated_at']),
            ]],
            'songs' => array_map(static fn (array $r): array => [
                'id' => (int) $r['id'], 'source_item_id' => $r['source_item_id'], 'title' => $r['title'], 'position' => (int) $r['position'],
                'tonality' => $r['tonality'], 'public_notes' => $r['public_notes'], 'admin_notes' => $r['admin_notes'],
                'almost_rule' => $r['almost_rule'], 'is_hidden' => (bool) $r['is_hidden'], 'is_admin_validated' => (bool) $r['is_admin_validated'],
                'proposal_status' => $r['proposal_status'], 'proposed_by_musician_id' => $int($r['proposed_by_musician_id']),
                'link' => $r['link'], 'created_at' => $dt($r['created_at']), 'updated_at' => $dt($r['updated_at']),
            ], $songs),
            'slots' => array_map(static fn (array $r): array => [
                'id' => (int) $r['id'], 'song_id' => (int) $r['song_id'], 'source_option_label' => $r['source_option_label'],
                'display_name' => $r['display_name'], 'family' => $r['family'], 'is_vocal' => (bool) $r['is_vocal'],
                'is_required' => (bool) $r['is_required'], 'position' => (int) $r['position'], 'admin_notes' => $r['admin_notes'],
            ], $slots),
            'musicians' => array_map(static fn (array $r): array => [
                'id' => (int) $r['id'], 'csv_import_id' => $int($r['csv_import_id']), 'full_name' => $r['full_name'],
                'short_name' => $r['short_name'], 'email' => $r['email'], 'declared_instruments_raw' => $r['declared_instruments_raw'],
                'max_songs' => $int($r['max_songs']), 'suggested_song_limit' => $int($r['suggested_song_limit']),
                'is_organizer' => (bool) $r['is_organizer'], 'admin_notes' => $r['admin_notes'], 'general_comment' => $r['general_comment'],
                'voted_at' => $dt($r['voted_at']), 'created_at' => $dt($r['created_at']), 'updated_at' => $dt($r['updated_at']),
            ], $musicians),
            'applications' => array_map(static fn (array $r): array => [
                'id' => (int) $r['id'], 'musician_id' => (int) $r['musician_id'], 'instrument_slot_id' => (int) $r['instrument_slot_id'],
                'source' => $r['source'], 'created_at' => $dt($r['created_at']),
            ], $related('applications', 'musician_id', $musicianIds, 'instrument_slot_id', $slotIds)),
            'application_comments' => array_map(static fn (array $r): array => [
                'id' => (int) $r['id'], 'musician_id' => (int) $r['musician_id'], 'song_id' => (int) $r['song_id'], 'text' => $r['text'],
            ], $related('application_comments', 'musician_id', $musicianIds, 'song_id', $songIds)),
            'admin_preferences' => array_map(static fn (array $r): array => [
                'id' => (int) $r['id'], 'musician_id' => (int) $r['musician_id'], 'song_id' => (int) $r['song_id'],
            ], $related('admin_preferences', 'musician_id', $musicianIds, 'song_id', $songIds)),
            'favorite_songs' => array_map(static fn (array $r): array => [
                'id' => (int) $r['id'], 'musician_id' => (int) $r['musician_id'], 'song_id' => (int) $r['song_id'],
            ], $related('musician_favorite_songs', 'musician_id', $musicianIds, 'song_id', $songIds)),
            'assignments' => array_map(static fn (array $r): array => [
                'id' => (int) $r['id'], 'instrument_slot_id' => (int) $r['instrument_slot_id'], 'musician_id' => (int) $r['musician_id'],
                'is_locked' => (bool) $r['is_locked'], 'reason' => $r['reason'], 'created_at' => $dt($r['created_at']), 'updated_at' => $dt($r['updated_at']),
            ], $slotIds === [] ? [] : $this->db->all('SELECT * FROM assignments WHERE instrument_slot_id IN ' . Db::in($slotIds) . ' ORDER BY id', $slotIds)),
            'published_snapshots' => array_map(static fn (array $r): array => [
                'id' => (int) $r['id'], 'kind' => $r['kind'], 'schema_version' => (int) $r['schema_version'],
                'snapshot_json' => $r['snapshot_json'], 'published_at' => $dt($r['published_at']),
            ], $this->db->all('SELECT * FROM published_snapshots WHERE confettura_id = ? ORDER BY published_at, id', [$confetturaId])),
        ];
    }

    /** Come model_dump_json(indent=2) di Pydantic. @param array<string, mixed> $backup */
    public static function encode(array $backup): string
    {
        $json = json_encode($backup, JSON_PRETTY_PRINT | JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_LINE_TERMINATORS | JSON_THROW_ON_ERROR);

        // PHP rientra di 4 spazi, Pydantic di 2 (le stringhe JSON non contengono a capo).
        return (string) preg_replace_callback('/^( +)/m', static fn (array $m): string => str_repeat(' ', intdiv(strlen($m[1]), 2)), $json);
    }

    public static function filename(string $name): string
    {
        $safe = '';
        foreach (mb_str_split($name) as $char) {
            $safe .= str_contains('<>:"/\\|?*', $char) || mb_ord($char) < 32 ? '_' : $char;
        }
        $safe = trim($safe, ' .');

        return 'Confettura_' . ($safe === '' ? 'backup' : $safe) . '.json';
    }

    /**
     * Ripristina il backup con nuovi ID (A17); rifiuta nome doppio o seconda
     * Confettura pubblica corrente.
     *
     * @param array<string, mixed> $backup validato da self::rules()
     */
    public function import(array $backup, ?string $nameOverride): int
    {
        $source = $backup['confettura'];
        $name = Py::strip($nameOverride ?? $source['name']);
        if ($name === '') {
            throw new HttpError(422, 'Il nome della Confettura non può essere vuoto.');
        }
        if (mb_strlen($name) > 200) {
            throw new HttpError(422, 'Il nome della Confettura non può superare 200 caratteri.');
        }
        if ($this->db->value('SELECT id FROM confetture WHERE name = ?', [$name]) !== null) {
            throw new HttpError(409, 'Esiste già una Confettura con questo nome. Scegli un nome alternativo.');
        }
        if ($source['is_public_current'] && $this->db->value('SELECT id FROM confetture WHERE is_public_current = true') !== null) {
            throw new HttpError(409, 'Esiste già una Confettura pubblica corrente. Disattivala prima di importare.');
        }
        try {
            return $this->db->transaction(fn (): int => $this->restore($backup, $name));
        } catch (\PDOException $error) {
            if (in_array($error->errorInfo[1] ?? null, [1062, 1452, 1451], true)) {
                throw new HttpError(409, 'Il backup contiene dati in conflitto e non è stato importato.');
            }
            throw $error;
        }
    }

    /** @param array<string, mixed> $backup */
    private function restore(array $backup, string $name): int
    {
        $source = $backup['confettura'];
        $confetturaId = $this->db->insert('confetture', [
            'name' => $name, 'event_date' => $source['event_date'], 'form_url' => $source['form_url'],
            'playlist_url' => $source['playlist_url'], 'is_public_current' => $source['is_public_current'],
            'voting_open' => $source['voting_open'], 'created_at' => $source['created_at'], 'updated_at' => $source['updated_at'],
        ]);
        $importIds = [];
        if ($backup['imports'] !== []) {
            $item = $backup['imports'][0];
            $importIds[$item['id']] = $this->db->insert('imports', [
                'confettura_id' => $confetturaId, 'form_structure_json' => $item['form_structure_json'],
                'structure_imported_at' => $item['structure_imported_at'], 'csv_filename' => $item['csv_filename'],
                'csv_sha256' => $item['csv_sha256'], 'original_csv_text' => $item['original_csv_text'],
                'working_csv_text' => $item['working_csv_text'], 'mapping_json' => $item['mapping_json'],
                'csv_imported_at' => $item['csv_imported_at'], 'validated_at' => $item['validated_at'],
            ]);
        }
        $songIds = [];
        foreach ($backup['songs'] as $item) {
            $songIds[$item['id']] = $this->db->insert('songs', [
                'confettura_id' => $confetturaId, 'source_item_id' => $item['source_item_id'], 'title' => $item['title'],
                'position' => $item['position'], 'tonality' => $item['tonality'], 'public_notes' => $item['public_notes'],
                'admin_notes' => $item['admin_notes'], 'almost_rule' => $item['almost_rule'], 'is_hidden' => $item['is_hidden'],
                'is_admin_validated' => $item['is_admin_validated'], 'proposal_status' => $item['proposal_status'],
                'link' => $item['link'], 'created_at' => $item['created_at'], 'updated_at' => $item['updated_at'],
            ]);
        }
        $slotIds = [];
        foreach ($backup['slots'] as $item) {
            $slotIds[$item['id']] = $this->db->insert('instrument_slots', [
                'song_id' => $songIds[$item['song_id']], 'source_option_label' => $item['source_option_label'],
                'display_name' => $item['display_name'], 'family' => $item['family'], 'is_vocal' => $item['is_vocal'],
                'is_required' => $item['is_required'], 'position' => $item['position'], 'admin_notes' => $item['admin_notes'],
            ]);
        }
        $musicianIds = [];
        foreach ($backup['musicians'] as $item) {
            $musicianIds[$item['id']] = $this->db->insert('musicians', [
                'confettura_id' => $confetturaId,
                'csv_import_id' => $item['csv_import_id'] === null ? null : $importIds[$item['csv_import_id']],
                'full_name' => $item['full_name'], 'short_name' => $item['short_name'], 'email' => $item['email'],
                'declared_instruments_raw' => $item['declared_instruments_raw'], 'max_songs' => $item['max_songs'],
                'suggested_song_limit' => $item['suggested_song_limit'], 'is_organizer' => $item['is_organizer'],
                'admin_notes' => $item['admin_notes'], 'general_comment' => $item['general_comment'],
                'voted_at' => $item['voted_at'], 'created_at' => $item['created_at'], 'updated_at' => $item['updated_at'],
            ]);
        }
        foreach ($backup['songs'] as $item) {
            if ($item['proposed_by_musician_id'] !== null) {
                // updated_at resta quello del backup (la colonna ha ON UPDATE).
                $this->db->exec('UPDATE songs SET proposed_by_musician_id = ?, updated_at = updated_at WHERE id = ?', [$musicianIds[$item['proposed_by_musician_id']], $songIds[$item['id']]]);
            }
        }
        foreach ($backup['applications'] as $item) {
            $this->db->insert('applications', [
                'musician_id' => $musicianIds[$item['musician_id']], 'instrument_slot_id' => $slotIds[$item['instrument_slot_id']],
                'source' => $item['source'], 'created_at' => $item['created_at'],
            ]);
        }
        foreach ($backup['application_comments'] as $item) {
            $this->db->insert('application_comments', ['musician_id' => $musicianIds[$item['musician_id']], 'song_id' => $songIds[$item['song_id']], 'text' => $item['text']]);
        }
        foreach ($backup['admin_preferences'] as $item) {
            $this->db->insert('admin_preferences', ['musician_id' => $musicianIds[$item['musician_id']], 'song_id' => $songIds[$item['song_id']]]);
        }
        foreach ($backup['favorite_songs'] as $item) {
            $this->db->insert('musician_favorite_songs', ['musician_id' => $musicianIds[$item['musician_id']], 'song_id' => $songIds[$item['song_id']]]);
        }
        foreach ($backup['assignments'] as $item) {
            $this->db->insert('assignments', [
                'instrument_slot_id' => $slotIds[$item['instrument_slot_id']], 'musician_id' => $musicianIds[$item['musician_id']],
                'is_locked' => $item['is_locked'], 'reason' => $item['reason'], 'created_at' => $item['created_at'], 'updated_at' => $item['updated_at'],
            ]);
        }
        foreach ($backup['published_snapshots'] as $item) {
            $this->db->insert('published_snapshots', [
                'confettura_id' => $confetturaId, 'kind' => $item['kind'], 'schema_version' => $item['schema_version'],
                'snapshot_json' => self::remapSnapshot($item['snapshot_json'], $musicianIds), 'published_at' => $item['published_at'],
            ]);
        }

        return $confetturaId;
    }

    /** @param array<int, int> $musicianIds */
    private static function remapSnapshot(string $json, array $musicianIds): string
    {
        $value = json_decode($json, false, 512, JSON_THROW_ON_ERROR);
        foreach ($value->songs ?? [] as $song) {
            foreach ($song->slots ?? [] as $slot) {
                $old = $slot->assignee_id ?? null;
                if ($old !== null) {
                    if (!isset($musicianIds[$old])) {
                        throw new HttpError(422, 'Uno snapshot riferisce un musicista non incluso nel backup.');
                    }
                    $slot->assignee_id = $musicianIds[$old];
                }
            }
        }

        // json.dumps(ensure_ascii=False, separators=(",", ":")) di Python.
        return json_encode($value, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_LINE_TERMINATORS | JSON_PRESERVE_ZERO_FRACTION | JSON_THROW_ON_ERROR);
    }

    /** Regole di ConfetturaBackupImportRequest. @return array<string, array<string, mixed>> */
    public static function requestRules(): array
    {
        return [
            'backup' => ['type' => 'object', 'forbid_extra' => true, 'fields' => self::backupFields(), 'after' => self::checkBackup(...)],
            'name_override' => ['type' => 'str', 'min_length' => 1, 'max_length' => 200, 'nullable' => true, 'default' => null],
        ];
    }

    /** @param array<string, array<string, mixed>> $fields @return array<string, mixed> */
    private static function list(array $fields, ?callable $after = null, bool $optional = false): array
    {
        $item = ['type' => 'object', 'forbid_extra' => true, 'fields' => $fields];
        if ($after !== null) {
            $item['after'] = $after;
        }
        $rule = ['type' => 'list', 'items' => $item];

        return $optional ? $rule + ['default' => []] : $rule;
    }

    /** @return array<string, array<string, mixed>> */
    private static function backupFields(): array
    {
        $id = ['type' => 'int', 'gt' => 0];
        $str = ['type' => 'str'];
        $nstr = ['type' => 'str', 'nullable' => true, 'required' => true];
        $bool = ['type' => 'bool'];
        $int = ['type' => 'int'];
        $dt = ['type' => 'datetime'];
        $ndt = ['type' => 'datetime', 'nullable' => true, 'required' => true];

        return [
            'schema_version' => $int,
            'app_version' => $str,
            'confettura' => ['type' => 'object', 'forbid_extra' => true, 'fields' => [
                'id' => $id, 'name' => ['type' => 'str', 'min_length' => 1, 'max_length' => 200], 'event_date' => ['type' => 'date'],
                'form_url' => $nstr, 'playlist_url' => ['type' => 'str', 'nullable' => true, 'default' => null],
                'is_public_current' => $bool, 'voting_open' => ['type' => 'bool', 'default' => true],
                'created_at' => $dt, 'updated_at' => $dt,
            ]],
            'imports' => self::list([
                'id' => $id, 'form_structure_json' => $nstr, 'structure_imported_at' => $ndt, 'csv_filename' => $nstr,
                'csv_sha256' => $nstr, 'original_csv_text' => $nstr, 'working_csv_text' => $nstr, 'mapping_json' => $nstr,
                'csv_imported_at' => $ndt, 'validated_at' => $ndt,
            ]),
            'songs' => self::list([
                'id' => $id, 'source_item_id' => $nstr, 'title' => $str, 'position' => $int, 'tonality' => $nstr,
                'public_notes' => $str, 'admin_notes' => $str, 'almost_rule' => $str, 'is_hidden' => $bool, 'is_admin_validated' => $bool,
                'proposal_status' => ['type' => 'literal', 'values' => ['pending', 'accepted', 'rejected'], 'nullable' => true, 'default' => null],
                'proposed_by_musician_id' => ['type' => 'int', 'gt' => 0, 'nullable' => true, 'default' => null],
                'link' => ['type' => 'str', 'max_length' => 500, 'nullable' => true, 'default' => null],
                'created_at' => $dt, 'updated_at' => $dt,
            ]),
            'slots' => self::list([
                'id' => $id, 'song_id' => $id, 'source_option_label' => $nstr, 'display_name' => $str, 'family' => $str,
                'is_vocal' => $bool, 'is_required' => $bool, 'position' => $int, 'admin_notes' => $str,
            ]),
            'musicians' => self::list([
                'id' => $id, 'csv_import_id' => ['type' => 'int', 'nullable' => true, 'required' => true], 'full_name' => $str,
                'short_name' => $nstr, 'email' => $nstr, 'declared_instruments_raw' => $str,
                // Campo dei backup precedenti: accettato e ignorato (affidabilità rimossa).
                'reliability' => ['type' => 'float', 'nullable' => true, 'default' => null],
                'max_songs' => ['type' => 'int', 'ge' => 1, 'nullable' => true, 'default' => null],
                'suggested_song_limit' => ['type' => 'int', 'nullable' => true, 'required' => true],
                'is_organizer' => $bool, 'admin_notes' => $str, 'general_comment' => ['type' => 'str', 'default' => ''],
                'voted_at' => ['type' => 'datetime', 'nullable' => true, 'default' => null], 'created_at' => $dt, 'updated_at' => $dt,
            ]),
            'applications' => self::list([
                'id' => $id, 'musician_id' => $id, 'instrument_slot_id' => $id,
                'source' => ['type' => 'literal', 'values' => ['csv', 'admin', 'form']], 'created_at' => $dt,
            ]),
            'application_comments' => self::list(['id' => $id, 'musician_id' => $id, 'song_id' => $id, 'text' => $str]),
            'admin_preferences' => self::list(['id' => $id, 'musician_id' => $id, 'song_id' => $id]),
            'favorite_songs' => self::list(['id' => $id, 'musician_id' => $id, 'song_id' => $id], null, true),
            'assignments' => self::list([
                'id' => $id, 'instrument_slot_id' => $id, 'musician_id' => $id, 'is_locked' => $bool,
                'reason' => ['type' => 'str', 'nullable' => true, 'default' => null], 'created_at' => $dt, 'updated_at' => $dt,
            ]),
            'published_snapshots' => self::list([
                'id' => $id, 'kind' => ['type' => 'literal', 'values' => ['provisional', 'official']],
                'schema_version' => $int, 'snapshot_json' => $str, 'published_at' => $dt,
            ], static function (array $item): array {
                $value = json_decode($item['snapshot_json'], false);
                if ($value === null && json_last_error() !== JSON_ERROR_NONE) {
                    throw new \InvalidArgumentException('Il contenuto JSON dello snapshot non è valido.');
                }
                if (!$value instanceof \stdClass) {
                    throw new \InvalidArgumentException('Il contenuto dello snapshot deve essere un oggetto JSON.');
                }

                return $item;
            }),
        ];
    }

    /** model_validator di ConfetturaBackup. @param array<string, mixed> $b @return array<string, mixed> */
    private static function checkBackup(array $b): array
    {
        if ($b['schema_version'] !== self::SCHEMA_VERSION) {
            throw new \InvalidArgumentException("Versione schema backup non supportata: {$b['schema_version']}.");
        }
        if (preg_match('/^\d+\.\d+\.\d+$/D', $b['app_version']) !== 1) {
            throw new \InvalidArgumentException('Versione applicazione backup non valida.');
        }
        if ((int) explode('.', $b['app_version'])[0] > (int) explode('.', self::APP_VERSION)[0]) {
            throw new \InvalidArgumentException('Il backup proviene da una versione non compatibile.');
        }
        foreach (['imports', 'songs', 'slots', 'musicians', 'applications', 'application_comments', 'admin_preferences', 'favorite_songs', 'assignments', 'published_snapshots'] as $collection) {
            $ids = array_column($b[$collection], 'id');
            if (count($ids) !== count(array_unique($ids))) {
                throw new \InvalidArgumentException("ID duplicati nella sezione '$collection'.");
            }
        }
        $set = static fn (string $c): array => array_fill_keys(array_column($b[$c], 'id'), true);
        $imports = $set('imports');
        $songs = $set('songs');
        $slots = $set('slots');
        $musicians = $set('musicians');
        if (count($b['imports']) > 1) {
            throw new \InvalidArgumentException("Una Confettura può contenere al massimo un'importazione.");
        }
        foreach ($b['musicians'] as $row) {
            if ($row['csv_import_id'] !== null && !isset($imports[$row['csv_import_id']])) {
                throw new \InvalidArgumentException("Un musicista riferisce un'importazione inesistente.");
            }
        }
        foreach ($b['songs'] as $row) {
            if ($row['proposed_by_musician_id'] !== null && !isset($musicians[$row['proposed_by_musician_id']])) {
                throw new \InvalidArgumentException('Un brano proposto riferisce un musicista inesistente.');
            }
        }
        foreach ($b['slots'] as $row) {
            if (!isset($songs[$row['song_id']])) {
                throw new \InvalidArgumentException('Uno slot riferisce un brano inesistente.');
            }
        }
        foreach ($b['applications'] as $row) {
            if (!isset($musicians[$row['musician_id']]) || !isset($slots[$row['instrument_slot_id']])) {
                throw new \InvalidArgumentException('Una candidatura riferisce dati inesistenti.');
            }
        }
        foreach ([...$b['application_comments'], ...$b['admin_preferences'], ...$b['favorite_songs']] as $row) {
            if (!isset($musicians[$row['musician_id']]) || !isset($songs[$row['song_id']])) {
                throw new \InvalidArgumentException('Un commento o una preferenza riferisce dati inesistenti.');
            }
        }
        foreach ($b['assignments'] as $row) {
            if (!isset($musicians[$row['musician_id']]) || !isset($slots[$row['instrument_slot_id']])) {
                throw new \InvalidArgumentException("Un'assegnazione riferisce dati inesistenti.");
            }
        }
        if (count(array_unique(array_column($b['assignments'], 'instrument_slot_id'))) !== count($b['assignments'])) {
            throw new \InvalidArgumentException("Uno slot ha più di un'assegnazione.");
        }

        return $b;
    }
}
