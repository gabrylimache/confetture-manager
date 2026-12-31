<?php

declare(strict_types=1);

namespace App\Routes;

use App\Domain\SlotFamilies;
use App\Http\HttpError;
use App\Http\Json;
use App\Http\Params;
use App\Http\Schema;
use App\Support\Clock;
use App\Support\Db;
use Psr\Http\Message\ResponseInterface as Response;
use Psr\Http\Message\ServerRequestInterface as Request;
use Slim\App;

/** Struttura dei brani e famiglie strumentali (routers/structure.py). */
final class StructureRoutes
{
    public const OFFICIAL = "(proposal_status IS NULL OR proposal_status = 'accepted')";

    public static function register(App $app, Db $db): void
    {
        $app->get('/api/confetture/{confettura_id}/structure', static function (Request $request, Response $response, array $args) use ($db): Response {
            $id = Params::pathInt($args, 'confettura_id');
            ConfettureRoutes::get($db, $id);

            return Json::respond($response, self::state($db, $id));
        });

        $app->get('/api/confetture/{confettura_id}/families', static function (Request $request, Response $response, array $args) use ($db): Response {
            $id = Params::pathInt($args, 'confettura_id');
            ConfettureRoutes::get($db, $id);

            return Json::respond($response, self::families($db, $id));
        });

        $app->patch('/api/confetture/{confettura_id}/families', static function (Request $request, Response $response, array $args) use ($db): Response {
            $id = Params::pathInt($args, 'confettura_id');
            [$data] = Schema::validate(Json::body($request), [
                'slots' => ['type' => 'list', 'min_length' => 1, 'max_length' => 5000, 'items' => ['type' => 'object', 'fields' => [
                    'id' => ['type' => 'int', 'gt' => 0],
                    'family' => ['type' => 'str', 'min_length' => 1, 'max_length' => 100, 'validate' => static function (string $value): string {
                        $family = trim($value);
                        if ($family === '') {
                            throw new \InvalidArgumentException('La famiglia non può essere vuota.');
                        }

                        return $family;
                    }],
                    'is_vocal' => ['type' => 'bool'],
                    'is_required' => ['type' => 'bool'],
                ]]],
            ], forbidExtra: true, after: static function (array $values): void {
                $ids = array_column($values['slots'], 'id');
                if (count($ids) !== count(array_unique($ids))) {
                    throw new \InvalidArgumentException('Uno slot può comparire una sola volta.');
                }
            });
            ConfettureRoutes::get($db, $id);
            $existing = array_map('intval', array_column(self::familyRows($db, $id), 'id'));
            $submitted = array_column($data['slots'], 'id');
            sort($existing);
            sort($submitted);
            if (array_values(array_unique($submitted)) !== array_values(array_unique($existing))) {
                throw new HttpError(422, 'La tabella deve contenere tutti e soli gli slot della Confettura.');
            }
            $db->transaction(static function () use ($db, $data): void {
                foreach ($data['slots'] as $slot) {
                    $db->update('instrument_slots', $slot['id'], [
                        'family' => $slot['family'], 'is_vocal' => $slot['is_vocal'], 'is_required' => $slot['is_required'],
                    ]);
                }
            });

            return Json::respond($response, self::families($db, $id));
        });

        $app->post('/api/confetture/{confettura_id}/form/structure', static function (Request $request, Response $response, array $args) use ($db): Response {
            $id = Params::pathInt($args, 'confettura_id');
            [$data] = Schema::validate(Json::body($request), [
                'structure' => ['type' => 'object', 'forbid_extra' => true, 'fields' => self::formStructureFields(), 'after' => self::validateFormStructure(...)],
                'selected_item_ids' => ['type' => 'list', 'min_length' => 1, 'max_length' => 1000, 'items' => ['type' => 'str']],
            ], forbidExtra: true, after: static function (array $values): void {
                $selected = $values['selected_item_ids'];
                if (count($selected) !== count(array_unique($selected))) {
                    throw new \InvalidArgumentException('Una domanda può essere selezionata una sola volta.');
                }
                $items = array_column($values['structure']['items'], null, 'item_id');
                foreach ($selected as $itemId) {
                    $item = $items[$itemId] ?? null;
                    if ($item === null) {
                        throw new \InvalidArgumentException("Domanda selezionata non presente: $itemId.");
                    }
                    if ($item['type'] !== 'CHECKBOX') {
                        throw new \InvalidArgumentException("La domanda '{$item['title']}' non è di tipo checkbox.");
                    }
                    if ($item['choices'] === []) {
                        throw new \InvalidArgumentException("La domanda '{$item['title']}' non contiene opzioni.");
                    }
                }
            });
            ConfettureRoutes::get($db, $id);
            $hasImport = $db->value('SELECT id FROM imports WHERE confettura_id = ?', [$id]) !== null;
            if ($hasImport || self::songs($db, $id) !== []) {
                throw new HttpError(409, 'La struttura di questa Confettura è già stata inizializzata.');
            }
            $selected = array_flip($data['selected_item_ids']);
            $items = array_values(array_filter($data['structure']['items'], static fn (array $item): bool => isset($selected[$item['item_id']])));
            usort($items, static fn (array $a, array $b): int => $a['index'] <=> $b['index']);

            $db->transaction(static function () use ($db, $id, $data, $items): void {
                $db->insert('imports', [
                    'confettura_id' => $id,
                    'form_structure_json' => json_encode($data['structure'], JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES | JSON_THROW_ON_ERROR),
                    'structure_imported_at' => Clock::nowUtc(),
                ]);
                foreach ($items as $songPosition => $item) {
                    $songId = $db->insert('songs', [
                        'confettura_id' => $id, 'source_item_id' => $item['item_id'], 'title' => $item['title'],
                        'position' => $songPosition, 'public_notes' => '', 'admin_notes' => '', 'almost_rule' => 'auto',
                        'is_hidden' => false, 'is_admin_validated' => false,
                    ]);
                    foreach ($item['choices'] as $slotPosition => $choice) {
                        $proposal = SlotFamilies::propose($choice);
                        $db->insert('instrument_slots', [
                            'song_id' => $songId, 'source_option_label' => $choice, 'display_name' => $choice,
                            'family' => $proposal['family'], 'is_vocal' => $proposal['is_vocal'],
                            'is_required' => $proposal['is_required'], 'position' => $slotPosition, 'admin_notes' => '',
                        ]);
                    }
                }
            });

            return Json::respond($response, self::state($db, $id), 201);
        });

        $app->post('/api/confetture/{confettura_id}/structure/manual-song', static function (Request $request, Response $response, array $args) use ($db): Response {
            $id = Params::pathInt($args, 'confettura_id');
            [$data] = Schema::validate(Json::body($request), [
                'title' => ['type' => 'str', 'min_length' => 1, 'max_length' => 2000],
                'notes' => ['type' => 'str', 'max_length' => 10000, 'default' => ''],
                'tonality' => ['type' => 'str', 'max_length' => 50, 'nullable' => true, 'default' => null],
                'public_notes' => ['type' => 'str', 'max_length' => 10000, 'default' => ''],
                'slots' => ['type' => 'list', 'max_length' => 500, 'default' => [], 'items' => self::manualSlotRule()],
            ], forbidExtra: true, after: static function (array $values): array {
                $title = trim($values['title']);
                if ($title === '') {
                    throw new \InvalidArgumentException('Il titolo del brano è obbligatorio.');
                }
                $values['title'] = $title;

                return $values;
            });
            ConfettureRoutes::get($db, $id);
            $songs = self::songs($db, $id);
            $position = $songs === [] ? 0 : max(array_map(static fn (array $s): int => (int) $s['position'], $songs)) + 1;
            $songId = $db->transaction(static function () use ($db, $id, $data, $position): int {
                $songId = $db->insert('songs', [
                    'confettura_id' => $id, 'title' => $data['title'], 'position' => $position,
                    'tonality' => $data['tonality'], 'public_notes' => $data['public_notes'], 'admin_notes' => $data['notes'],
                    'almost_rule' => 'auto', 'is_hidden' => false, 'is_admin_validated' => false,
                ]);
                foreach ($data['slots'] as $slotPosition => $slot) {
                    $proposal = SlotFamilies::for($slot['display_name'], $slot['family']);
                    $db->insert('instrument_slots', [
                        'song_id' => $songId, 'source_option_label' => null, 'display_name' => $slot['display_name'],
                        'family' => $proposal['family'], 'is_vocal' => $proposal['is_vocal'],
                        'is_required' => $slot['is_required'] ?? $proposal['is_required'],
                        'position' => $slotPosition, 'admin_notes' => '',
                    ]);
                }

                return $songId;
            });

            return Json::respond($response, self::serializeSong($db, $db->one('SELECT * FROM songs WHERE id = ?', [$songId])), 201);
        });
    }

    /** Regola di ManualSlotCreate, condivisa con altre rotte. @return array<string, mixed> */
    public static function manualSlotRule(): array
    {
        return ['type' => 'object', 'forbid_extra' => true, 'fields' => [
            'display_name' => ['type' => 'str', 'min_length' => 1, 'max_length' => 500],
            'family' => ['type' => 'str', 'min_length' => 1, 'max_length' => 100, 'nullable' => true, 'default' => null],
            'is_required' => ['type' => 'bool', 'nullable' => true, 'default' => null],
        ], 'after' => static function (array $values): array {
            if (trim($values['display_name']) === '') {
                throw new \InvalidArgumentException('Il nome dello slot è obbligatorio.');
            }
            if ($values['family'] !== null) {
                $values['family'] = trim($values['family']) === '' ? null : trim($values['family']);
            }

            return $values;
        }];
    }

    /** @return array<string, array<string, mixed>> */
    public static function formStructureFields(): array
    {
        return [
            'schema_version' => ['type' => 'literal', 'values' => [1]],
            'exported_at' => ['type' => 'str', 'min_length' => 1, 'max_length' => 100, 'validate' => static function (string $value): string {
                if (!self::isIsoWithTimezone($value, $hasTimezone)) {
                    throw new \InvalidArgumentException('La data di esportazione non è ISO 8601 valida.');
                }
                if (!$hasTimezone) {
                    throw new \InvalidArgumentException('La data di esportazione deve includere il fuso orario.');
                }

                return $value;
            }],
            'form_id' => ['type' => 'str', 'min_length' => 1, 'max_length' => 500],
            'form_title' => ['type' => 'str', 'min_length' => 1, 'max_length' => 2000],
            'items' => ['type' => 'list', 'max_length' => 1000, 'items' => ['type' => 'object', 'forbid_extra' => true, 'fields' => [
                'item_id' => ['type' => 'str', 'min_length' => 1, 'max_length' => 200],
                'index' => ['type' => 'int', 'ge' => 0],
                'title' => ['type' => 'str', 'max_length' => 2000],
                'help_text' => ['type' => 'str', 'max_length' => 5000, 'default' => ''],
                'type' => ['type' => 'str', 'min_length' => 1, 'max_length' => 50],
                'choices' => ['type' => 'list', 'max_length' => 500, 'default' => [], 'items' => ['type' => 'str']],
                'has_other' => ['type' => 'bool', 'default' => false],
            ], 'after' => static function (array $item): void {
                if (trim($item['item_id']) === '') {
                    throw new \InvalidArgumentException("L'id dell'elemento non può essere vuoto.");
                }
                if (trim($item['title']) === '') {
                    throw new \InvalidArgumentException("Il titolo dell'elemento non può essere vuoto.");
                }
                if (trim($item['type']) === '') {
                    throw new \InvalidArgumentException("Il tipo dell'elemento non può essere vuoto.");
                }
                foreach ($item['choices'] as $choice) {
                    if (trim($choice) === '') {
                        throw new \InvalidArgumentException('Le opzioni non possono essere vuote.');
                    }
                }
            }]],
        ];
    }

    /** @param array<string, mixed> $structure */
    public static function validateFormStructure(array $structure): void
    {
        if (trim($structure['form_id']) === '' || trim($structure['form_title']) === '') {
            throw new \InvalidArgumentException('Id e titolo del Form sono obbligatori.');
        }
        $ids = array_column($structure['items'], 'item_id');
        if (count($ids) !== count(array_unique($ids))) {
            throw new \InvalidArgumentException('Gli id degli elementi devono essere univoci.');
        }
        $indices = array_column($structure['items'], 'index');
        if (count($indices) !== count(array_unique($indices))) {
            throw new \InvalidArgumentException('Gli indici degli elementi devono essere univoci.');
        }
    }

    /** Come datetime.fromisoformat di Python 3.12 (con «Z» accettata). */
    private static function isIsoWithTimezone(string $value, ?bool &$hasTimezone): bool
    {
        $pattern = '/^\d{4}-\d{2}-\d{2}(?:[T ](\d{2})(?::?(\d{2})(?::?(\d{2})(?:[.,]\d{1,6})?)?)?)?(Z|[+-]\d{2}(?::?\d{2}(?::?\d{2}(?:\.\d{1,6})?)?)?)?$/';
        if (preg_match($pattern, $value, $match) !== 1) {
            return false;
        }
        $hasTimezone = ($match[4] ?? '') !== '';

        return checkdate((int) substr($value, 5, 2), (int) substr($value, 8, 2), (int) substr($value, 0, 4));
    }

    /** @return list<array<string, mixed>> */
    public static function songs(Db $db, int $confetturaId): array
    {
        return $db->all('SELECT * FROM songs WHERE confettura_id = ? AND ' . self::OFFICIAL . ' ORDER BY position, id', [$confetturaId]);
    }

    /** @return array<string, mixed> */
    private static function state(Db $db, int $id): array
    {
        $songs = self::songs($db, $id);
        $structure = $db->value('SELECT form_structure_json FROM imports WHERE confettura_id = ?', [$id]);

        return [
            'confettura_id' => $id,
            'mode' => $structure !== null ? 'form' : ($songs !== [] ? 'manual' : 'empty'),
            'songs' => array_map(static fn (array $song): array => self::serializeSong($db, $song), $songs),
        ];
    }

    /** @param array<string, mixed> $song @return array<string, mixed> */
    private static function serializeSong(Db $db, array $song): array
    {
        $slots = $db->all('SELECT * FROM instrument_slots WHERE song_id = ? ORDER BY position, id', [$song['id']]);

        return [
            'id' => (int) $song['id'],
            'source_item_id' => $song['source_item_id'],
            'title' => $song['title'],
            'position' => (int) $song['position'],
            'admin_notes' => $song['admin_notes'],
            'slots' => array_map(static fn (array $slot): array => [
                'id' => (int) $slot['id'],
                'source_option_label' => $slot['source_option_label'],
                'display_name' => $slot['display_name'],
                'family' => $slot['family'],
                'is_vocal' => (bool) $slot['is_vocal'],
                'is_required' => (bool) $slot['is_required'],
                'position' => (int) $slot['position'],
            ], $slots),
        ];
    }

    /** @return list<array<string, mixed>> */
    private static function familyRows(Db $db, int $id): array
    {
        return $db->all(
            'SELECT sl.*, s.title AS song_title FROM instrument_slots sl JOIN songs s ON sl.song_id = s.id
             WHERE s.confettura_id = ? AND ' . str_replace('proposal_status', 's.proposal_status', self::OFFICIAL) . '
             ORDER BY s.position, sl.position, sl.id',
            [$id],
        );
    }

    /** @return array<string, mixed> */
    private static function families(Db $db, int $id): array
    {
        return [
            'confettura_id' => $id,
            'slots' => array_map(static function (array $slot): array {
                $proposal = SlotFamilies::propose($slot['display_name']);

                return [
                    'id' => (int) $slot['id'],
                    'song_id' => (int) $slot['song_id'],
                    'song_title' => $slot['song_title'],
                    'display_name' => $slot['display_name'],
                    'family' => $slot['family'],
                    'is_vocal' => (bool) $slot['is_vocal'],
                    'is_required' => (bool) $slot['is_required'],
                    'suggested_family' => $proposal['family'],
                    'suggested_is_vocal' => $proposal['is_vocal'],
                    'suggested_is_required' => $proposal['is_required'],
                    'position' => (int) $slot['position'],
                ];
            }, self::familyRows($db, $id)),
        ];
    }
}
