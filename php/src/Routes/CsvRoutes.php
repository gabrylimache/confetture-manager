<?php

declare(strict_types=1);

namespace App\Routes;

use App\Csv\CsvImport;
use App\Csv\CsvParseError;
use App\Csv\CsvWorkflow;
use App\Http\HttpError;
use App\Http\Json;
use App\Http\Params;
use App\Http\Schema;
use App\Http\ValidationError;
use App\Support\Clock;
use App\Support\Db;
use App\Support\Py;
use Psr\Http\Message\ResponseInterface as Response;
use Psr\Http\Message\ServerRequestInterface as Request;
use Slim\App;

/** Wizard di import del CSV delle risposte (routers/csv_import.py). */
final class CsvRoutes
{
    private const ROLES = ['name', 'email', 'declared_instruments', 'general_comment', 'song', 'ignore'];

    public function __construct(private readonly Db $db)
    {
    }

    public static function register(App $app, Db $db): void
    {
        $routes = new self($db);

        $app->get('/api/confetture/{confettura_id}/csv', static function (Request $request, Response $response, array $args) use ($routes): Response {
            $id = Params::pathInt($args, 'confettura_id');
            $routes->confettura($id);

            return Json::respond($response, $routes->preview($routes->import($id), $routes->songs($id)));
        });

        $app->post('/api/confetture/{confettura_id}/csv/preview', static function (Request $request, Response $response, array $args) use ($routes, $db): Response {
            $id = Params::pathInt($args, 'confettura_id');
            $filename = Params::query($request, 'filename', ['type' => 'str', 'required' => true, 'min_length' => 1, 'max_length' => 255]);
            $routes->confettura($id);
            $songs = $routes->songs($id);
            if ($songs === []) {
                throw new HttpError(409, 'Crea o importa la struttura dei brani prima di caricare il CSV.');
            }
            $existing = $routes->import($id);
            if ($existing !== null && $existing['csv_sha256'] !== null) {
                throw new HttpError(409, "È già presente un CSV attivo. Per sostituirlo serve ripristinare l'importazione.");
            }
            $safe = Py::strip(self::baseName($filename));
            if ($safe === '' || $safe === '.' || $safe === '..') {
                throw new HttpError(422, 'Nome file CSV non valido.');
            }
            $raw = (string) $request->getBody();
            if (!mb_check_encoding($raw, 'UTF-8')) {
                throw new HttpError(422, 'Il file CSV deve essere codificato in UTF-8.');
            }
            try {
                CsvImport::parse($raw);
            } catch (CsvParseError $error) {
                throw new HttpError(422, "Riga {$error->lineNumber}: {$error->getMessage()}");
            }
            $values = [
                'csv_filename' => $safe, 'csv_sha256' => hash('sha256', $raw), 'original_csv_text' => $raw,
                'working_csv_text' => $raw, 'mapping_json' => null, 'csv_imported_at' => null, 'validated_at' => null,
            ];
            if ($existing === null) {
                $db->insert('imports', ['confettura_id' => $id, 'form_structure_json' => null, 'structure_imported_at' => null, ...$values]);
            } else {
                $db->update('imports', (int) $existing['id'], $values);
            }

            return Json::respond($response, $routes->preview($routes->import($id), $songs));
        });

        $app->post('/api/confetture/{confettura_id}/csv/validate', static function (Request $request, Response $response, array $args) use ($routes, $db): Response {
            $id = Params::pathInt($args, 'confettura_id');
            $payload = self::mapping(Json::body($request));
            $routes->confettura($id);
            $import = $routes->import($id);
            if ($import === null || $import['original_csv_text'] === null || $import['csv_sha256'] === null) {
                throw new HttpError(409, 'Carica prima il CSV della Confettura.');
            }
            if ($import['csv_imported_at'] !== null) {
                throw new HttpError(409, 'Questo CSV è già stato importato.');
            }
            [$validation, $working] = $routes->validateSaved($id, $import['original_csv_text'], $payload);
            $db->update('imports', (int) $import['id'], [
                'mapping_json' => self::mappingJson($payload),
                'working_csv_text' => $working,
                'validated_at' => $validation['valid'] ? Clock::nowUtc() : null,
            ]);

            return Json::respond($response, $validation);
        });

        $app->post('/api/confetture/{confettura_id}/csv/import', static function (Request $request, Response $response, array $args) use ($routes, $db): Response {
            $id = Params::pathInt($args, 'confettura_id');
            $routes->confettura($id);
            $import = $routes->import($id);
            if ($import === null || $import['original_csv_text'] === null || $import['csv_sha256'] === null || $import['mapping_json'] === null) {
                throw new HttpError(409, 'Carica il CSV e completa il mapping prima di approvare.');
            }
            if ($import['csv_imported_at'] !== null) {
                throw new HttpError(409, 'Questo CSV è già stato importato.');
            }
            $payload = self::mapping(json_decode($import['mapping_json'], true));
            [$validation, $working] = $routes->validateSaved($id, $import['original_csv_text'], $payload);
            $db->update('imports', (int) $import['id'], ['working_csv_text' => $working, 'validated_at' => $validation['valid'] ? Clock::nowUtc() : null]);
            if (!$validation['valid']) {
                throw new HttpError(422, ['message' => 'Il CSV contiene errori bloccanti.', 'issues' => $validation['issues']]);
            }
            // La validazione è ricalcolata immediatamente prima di qualsiasi scrittura.
            $rechecked = CsvWorkflow::validate(CsvImport::parse($working), $payload['columns'], $routes->songs($id), $routes->existingNames($id));
            if ($rechecked['issues'] !== []) {
                throw new HttpError(422, ['message' => 'Il CSV contiene errori bloccanti.', 'issues' => $rechecked['issues']]);
            }
            try {
                $db->transaction(static function () use ($db, $id, $import, $rechecked): void {
                    foreach ($rechecked['participants'] as $participant) {
                        $musicianId = $db->insert('musicians', [
                            'confettura_id' => $id, 'csv_import_id' => $import['id'], 'full_name' => $participant['full_name'],
                            'short_name' => null, 'email' => $participant['email'],
                            'declared_instruments_raw' => $participant['declared_instruments_raw'],
                            'admin_notes' => $participant['general_comment'] !== null ? "Commento del musicista in fase di import: {$participant['general_comment']}" : '',
                            'general_comment' => '', 'is_organizer' => false, 'created_at' => Clock::nowUtc(), 'updated_at' => Clock::nowUtc(),
                        ]);
                        foreach ($participant['applications'] as $application) {
                            $db->insert('applications', ['musician_id' => $musicianId, 'instrument_slot_id' => $application['slot_id'], 'source' => 'csv', 'created_at' => Clock::nowUtc()]);
                        }
                        foreach ($participant['comments'] as $comment) {
                            $db->insert('application_comments', ['musician_id' => $musicianId, 'song_id' => $comment['song_id'], 'text' => $comment['text']]);
                        }
                    }
                    $db->update('imports', (int) $import['id'], ['csv_imported_at' => Clock::nowUtc(), 'validated_at' => Clock::nowUtc()]);
                });
            } catch (\PDOException $error) {
                if (($error->errorInfo[1] ?? null) === 1062) {
                    throw new HttpError(409, "L'importazione viola un vincolo di unicità; nessun dato è stato importato.");
                }
                throw $error;
            }

            return Json::respond($response, [
                'imported' => true,
                'musician_count' => count($rechecked['participants']),
                'application_count' => array_sum(array_map(static fn (array $p): int => count($p['applications']), $rechecked['participants'])),
            ]);
        });

        $app->post('/api/confetture/{confettura_id}/csv/reset', static function (Request $request, Response $response, array $args) use ($routes, $db): Response {
            $id = Params::pathInt($args, 'confettura_id');
            $routes->confettura($id);
            $import = $routes->import($id);
            if ($import === null || $import['csv_sha256'] === null) {
                throw new HttpError(409, "Non c'è un'importazione CSV da ripristinare.");
            }
            $ids = array_fill_keys(array_map('intval', $db->column('SELECT id FROM musicians WHERE csv_import_id = ?', [$import['id']])), true);
            if ($import['csv_imported_at'] !== null) {
                $unsafe = new HttpError(409, 'Non è possibile identificare con sicurezza tutti i dati creati dal CSV; il ripristino è stato annullato.');
                $data = json_decode($import['mapping_json'] ?? '', true);
                if ($data === null) {
                    throw $unsafe;
                }
                try {
                    $saved = self::mapping($data);
                } catch (ValidationError) {
                    throw $unsafe;
                }
                $nameColumn = null;
                foreach ($saved['columns'] as $column) {
                    if ($column['role'] === 'name') {
                        $nameColumn = $column;
                        break;
                    }
                }
                if ($nameColumn === null) {
                    throw $unsafe;
                }
                try {
                    $document = CsvImport::parse($import['working_csv_text'] ?? $import['original_csv_text'] ?? '');
                } catch (CsvParseError) {
                    throw $unsafe;
                }
                $legacy = [];
                foreach ($document['records'] as $record) {
                    $legacy[$record['cells'][$nameColumn['column_index']]] = true;
                }
                if ($legacy !== []) {
                    $names = array_map('strval', array_keys($legacy));
                    foreach ($db->column('SELECT id FROM musicians WHERE confettura_id = ? AND csv_import_id IS NULL AND full_name IN ' . Db::in($names), [$id, ...$names]) as $mid) {
                        $ids[(int) $mid] = true;
                    }
                }
                foreach ($db->column(
                    "SELECT DISTINCT m.id FROM musicians m JOIN applications a ON a.musician_id = m.id
                     WHERE m.confettura_id = ? AND m.csv_import_id IS NULL AND a.source = 'csv'",
                    [$id],
                ) as $mid) {
                    $ids[(int) $mid] = true;
                }
            }
            $list = array_keys($ids);
            $db->transaction(static function () use ($db, $list, $import): void {
                if ($list !== []) {
                    $db->exec('DELETE FROM musicians WHERE id IN ' . Db::in($list), $list);
                }
                $db->update('imports', (int) $import['id'], [
                    'csv_filename' => null, 'csv_sha256' => null, 'original_csv_text' => null, 'working_csv_text' => null,
                    'mapping_json' => null, 'csv_imported_at' => null, 'validated_at' => null,
                ]);
            });

            return Json::respond($response, ['reset' => true, 'deleted_musician_count' => count($list)]);
        });
    }

    /** PurePosixPath(filename.replace("\\", "/")).name di Python. */
    private static function baseName(string $filename): string
    {
        $parts = array_values(array_filter(explode('/', str_replace('\\', '/', $filename)), static fn (string $p): bool => $p !== '' && $p !== '.'));

        return $parts === [] ? '' : $parts[count($parts) - 1];
    }

    private function confettura(int $id): void
    {
        if ($this->db->value('SELECT id FROM confetture WHERE id = ?', [$id]) === null) {
            throw new HttpError(404, 'Confettura non trovata.');
        }
    }

    /** @return array<string, mixed>|null */
    private function import(int $id): ?array
    {
        return $this->db->one('SELECT * FROM imports WHERE confettura_id = ?', [$id]);
    }

    /** @return array<string, true> */
    private function existingNames(int $id): array
    {
        return array_fill_keys(array_map('strval', $this->db->column('SELECT full_name FROM musicians WHERE confettura_id = ?', [$id])), true);
    }

    /** @return list<array{id: int, title: string, slot_options: list<array{0: int, 1: string}>}> */
    private function songs(int $id): array
    {
        $songs = $this->db->all(
            "SELECT id, title FROM songs WHERE confettura_id = ? AND (proposal_status IS NULL OR proposal_status = 'accepted') ORDER BY position, id",
            [$id],
        );
        $result = [];
        foreach ($songs as $song) {
            $slots = $this->db->all('SELECT id, source_option_label, display_name FROM instrument_slots WHERE song_id = ? ORDER BY position, id', [$song['id']]);
            $result[] = [
                'id' => (int) $song['id'],
                'title' => $song['title'],
                'slot_options' => array_map(static fn (array $slot): array => [
                    (int) $slot['id'],
                    ($slot['source_option_label'] ?? '') !== '' ? $slot['source_option_label'] : $slot['display_name'],
                ], $slots),
            ];
        }

        return $result;
    }

    /** CsvMappingSubmit. @return array{columns: list<array<string, mixed>>, accepted_cell_repairs: list<array<string, mixed>>, cell_edits: list<array<string, mixed>>} */
    private static function mapping(mixed $data): array
    {
        [$values] = Schema::validate($data, [
            'columns' => ['type' => 'list', 'min_length' => 1, 'max_length' => 1000, 'items' => ['type' => 'object', 'forbid_extra' => true, 'fields' => [
                'column_index' => ['type' => 'int', 'ge' => 0],
                'role' => ['type' => 'literal', 'values' => self::ROLES, 'error_type' => 'enum', 'nullable' => true, 'required' => true],
                'header_text' => ['type' => 'str', 'max_length' => 2000],
                'song_id' => ['type' => 'int', 'gt' => 0, 'nullable' => true, 'default' => null],
            ], 'after' => static function (array $column): array {
                if ($column['role'] === 'song' && $column['song_id'] === null) {
                    throw new \InvalidArgumentException('Una colonna brano deve essere associata a un brano.');
                }
                if ($column['role'] !== 'song' && $column['song_id'] !== null) {
                    throw new \InvalidArgumentException('Solo una colonna brano può avere un brano associato.');
                }

                return $column;
            }]],
            'accepted_cell_repairs' => ['type' => 'list', 'max_length' => 10000, 'default' => [], 'items' => ['type' => 'object', 'forbid_extra' => true, 'fields' => [
                'row_number' => ['type' => 'int', 'ge' => 2],
                'column_index' => ['type' => 'int', 'ge' => 0],
                'accepted_value' => ['type' => 'str', 'max_length' => 10000],
            ]]],
            'cell_edits' => ['type' => 'list', 'max_length' => 10000, 'default' => [], 'items' => ['type' => 'object', 'forbid_extra' => true, 'fields' => [
                'row_number' => ['type' => 'int', 'ge' => 2],
                'column_index' => ['type' => 'int', 'ge' => 0],
                'value' => ['type' => 'str', 'max_length' => 10000],
            ]]],
        ], forbidExtra: true, after: static function (array $values): array {
            $indexes = array_column($values['columns'], 'column_index');
            if (count($indexes) !== count(array_unique($indexes))) {
                throw new \InvalidArgumentException('Una colonna può essere mappata una sola volta.');
            }
            $cells = static fn (array $items): array => array_map(static fn (array $i): string => $i['row_number'] . ':' . $i['column_index'], $items);
            if (count(array_unique($cells($values['accepted_cell_repairs']))) !== count($values['accepted_cell_repairs'])) {
                throw new \InvalidArgumentException('Una cella può essere corretta una sola volta.');
            }
            if (count(array_unique($cells($values['cell_edits']))) !== count($values['cell_edits'])) {
                throw new \InvalidArgumentException('Una cella può essere modificata una sola volta.');
            }

            return $values;
        });
        $order = static fn (array $item, array $keys): array => array_combine($keys, array_map(static fn (string $k): mixed => $item[$k], $keys));

        return [
            'columns' => array_map(static fn (array $c): array => $order($c, ['column_index', 'role', 'header_text', 'song_id']), $values['columns']),
            'accepted_cell_repairs' => array_map(static fn (array $c): array => $order($c, ['row_number', 'column_index', 'accepted_value']), $values['accepted_cell_repairs']),
            'cell_edits' => array_map(static fn (array $c): array => $order($c, ['row_number', 'column_index', 'value']), $values['cell_edits']),
        ];
    }

    /** Come model_dump_json di Pydantic. @param array<string, mixed> $payload */
    private static function mappingJson(array $payload): string
    {
        return json_encode($payload, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES | JSON_THROW_ON_ERROR);
    }

    /** @param array<string, mixed>|null $import @param list<array<string, mixed>> $songs @return array<string, mixed> */
    private function preview(?array $import, array $songs): array
    {
        if ($import === null || $import['original_csv_text'] === null || $import['csv_sha256'] === null) {
            return [
                'filename' => null, 'sha256' => null, 'imported' => false, 'validated' => false, 'columns' => [], 'cell_repairs' => [],
                'sample_rows' => [], 'row_numbers' => [], 'row_count' => 0, 'mapping' => null, 'cell_edits' => [],
            ];
        }
        $source = ($import['working_csv_text'] ?? '') !== '' ? $import['working_csv_text'] : $import['original_csv_text'];
        try {
            $document = CsvImport::parse($source);
        } catch (CsvParseError $error) {
            throw new HttpError(422, "Riga {$error->lineNumber}: {$error->getMessage()}");
        }
        $storedData = $import['mapping_json'] !== null ? json_decode($import['mapping_json'], true) : null;
        $stored = [];
        if (is_array($storedData)) {
            try {
                foreach (self::mapping(['columns' => $storedData['columns'] ?? []] + ['accepted_cell_repairs' => [], 'cell_edits' => []])['columns'] as $column) {
                    $stored[$column['column_index']] = $column;
                }
            } catch (ValidationError) {
                $stored = [];
            }
        }
        $columns = [];
        foreach ($document['headers'] as $index => $header) {
            $proposal = CsvImport::proposeRepair($header);
            [$role, $songId] = self::suggest($header, $songs);
            $column = $stored[$index] ?? null;
            $columns[] = [
                'column_index' => $index,
                'header' => $header,
                'repair_suggestion' => $proposal['proposed'] ?? null,
                'suggested_role' => $column !== null && $column['role'] !== null ? $column['role'] : $role,
                'suggested_song_id' => $column !== null && $column['role'] === 'song' ? $column['song_id'] : $songId,
                'sample_values' => array_map(static fn (array $r): string => $r['cells'][$index], array_slice($document['records'], 0, 10)),
            ];
        }
        $original = CsvImport::parse($import['original_csv_text']);
        $accepted = [];
        foreach (is_array($storedData) ? ($storedData['accepted_cell_repairs'] ?? []) : [] as $item) {
            if (is_array($item) && isset($item['row_number'], $item['column_index'], $item['accepted_value'])) {
                $accepted[$item['row_number'] . ':' . $item['column_index'] . ':' . $item['accepted_value']] = true;
            }
        }
        $repairs = [];
        foreach ($original['records'] as $record) {
            foreach ($record['cells'] as $index => $value) {
                $proposal = CsvImport::proposeRepair($value);
                if ($proposal !== null) {
                    $repairs[] = [
                        'row_number' => $record['row_number'],
                        'column_index' => $index,
                        'header' => $original['headers'][$index],
                        'original' => $proposal['original'],
                        'proposed' => $proposal['proposed'],
                        'accepted' => isset($accepted[$record['row_number'] . ':' . $index . ':' . $proposal['proposed']]),
                    ];
                }
            }
        }
        $mapping = null;
        $edits = [];
        if (is_array($storedData)) {
            $mapping = array_values($stored);
            $edits = $storedData['cell_edits'] ?? [];
        }

        return [
            'filename' => $import['csv_filename'],
            'sha256' => $import['csv_sha256'],
            'imported' => $import['csv_imported_at'] !== null,
            'validated' => $import['validated_at'] !== null,
            'columns' => $columns,
            'cell_repairs' => $repairs,
            'sample_rows' => array_map(static fn (array $r): array => $r['cells'], $document['records']),
            'row_numbers' => array_map(static fn (array $r): int => $r['row_number'], $original['records']),
            'row_count' => count($document['records']),
            'mapping' => $mapping,
            'cell_edits' => $edits,
        ];
    }

    /** @param list<array<string, mixed>> $songs @return array{0: string, 1: ?int} */
    private static function suggest(string $header, array $songs): array
    {
        $proposal = CsvImport::proposeRepair($header);
        $effective = $proposal['proposed'] ?? $header;
        $normalized = Py::fold($effective);
        foreach ($songs as $song) {
            if ($effective === $song['title']) {
                return ['song', $song['id']];
            }
        }
        $contains = static function (array $tokens) use ($normalized): bool {
            foreach ($tokens as $token) {
                if (str_contains($normalized, $token)) {
                    return true;
                }
            }

            return false;
        };
        if ($contains(['email', 'e-mail', 'posta elettronica'])) {
            return ['email', null];
        }
        if ($contains(['strument', 'instrument'])) {
            return ['declared_instruments', null];
        }
        if ($contains(['comment', 'dubbi'])) {
            return ['general_comment', null];
        }
        if (in_array(Py::strip($normalized), ['nome', 'nome e cognome', 'name', 'full name'], true)) {
            return ['name', null];
        }

        return ['ignore', null];
    }

    /**
     * @param array<string, mixed> $payload
     * @return array{0: array<string, mixed>, 1: string}
     */
    private function validateSaved(int $id, string $text, array $payload): array
    {
        $invalid = static fn (array $issue): array => [['valid' => false, 'issues' => [$issue], 'musician_count' => 0, 'application_count' => 0], $text];
        try {
            $document = CsvImport::parse($text);
        } catch (CsvParseError $error) {
            return $invalid(CsvWorkflow::issue('unreadable_row', "Riga {$error->lineNumber}: {$error->getMessage()}", $error->lineNumber));
        }
        $headers = $document['headers'];
        foreach ($payload['columns'] as $column) {
            if ($column['column_index'] >= count($headers)) {
                continue;
            }
            $proposal = CsvImport::proposeRepair($headers[$column['column_index']]);
            if ($proposal !== null && $column['role'] === 'song' && Py::strip($column['header_text']) === $proposal['original']) {
                return $invalid(CsvWorkflow::issue(
                    'unassociated_song_column',
                    "Confermare o correggere l'intestazione proposta prima di associare la colonna a un brano.",
                    null,
                    $column['column_index'],
                    $headers[$column['column_index']],
                ));
            }
        }
        $songs = $this->songs($id);
        $working = $text;
        $repairs = array_map(static fn (array $r): array => [$r['row_number'], $r['column_index'], $r['accepted_value']], $payload['accepted_cell_repairs']);
        if ($repairs !== []) {
            try {
                CsvWorkflow::applyRepairs($document, $repairs);
            } catch (\InvalidArgumentException $error) {
                return $invalid(CsvWorkflow::issue('invalid_repair', $error->getMessage()));
            }
        }
        $edits = $repairs;
        foreach ($payload['cell_edits'] as $edit) {
            $edits[] = [$edit['row_number'], $edit['column_index'], $edit['value']];
        }
        foreach ($payload['columns'] as $column) {
            if ($column['column_index'] < count($headers) && Py::strip($column['header_text']) !== $headers[$column['column_index']]) {
                $edits[] = [1, $column['column_index'], $column['header_text']];
            }
        }
        if ($edits !== []) {
            try {
                $working = CsvWorkflow::applyEdits($document, $edits);
            } catch (\InvalidArgumentException $error) {
                return $invalid(CsvWorkflow::issue('invalid_edit', $error->getMessage()));
            }
        }
        $result = CsvWorkflow::validate(CsvImport::parse($working), $payload['columns'], $songs, $this->existingNames($id));
        $valid = $result['issues'] === [];

        return [[
            'valid' => $valid,
            'issues' => $result['issues'],
            'musician_count' => $valid ? count($result['participants']) : 0,
            'application_count' => $valid ? array_sum(array_map(static fn (array $p): int => count($p['applications']), $result['participants'])) : 0,
        ], $working];
    }
}
