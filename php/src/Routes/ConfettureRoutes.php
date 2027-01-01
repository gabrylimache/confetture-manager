<?php

declare(strict_types=1);

namespace App\Routes;

use App\Domain\Publishing;
use App\Http\HttpError;
use App\Http\Json;
use App\Http\Params;
use App\Http\Schema;
use App\Support\Db;
use App\Support\Dt;
use Psr\Http\Message\ResponseInterface as Response;
use Psr\Http\Message\ServerRequestInterface as Request;
use Slim\App;

/** /api/confetture: elenco, creazione, modifica, cancellazione, snapshot (routers/confetture.py). */
final class ConfettureRoutes
{
    public static function register(App $app, Db $db, callable $publishToSite): void
    {
        $app->get('/api/confetture', static function (Request $request, Response $response) use ($db): Response {
            $rows = $db->all('SELECT * FROM confetture ORDER BY event_date DESC, id DESC');

            return Json::respond($response, array_map(self::read(...), $rows));
        });

        $app->post('/api/confetture', static function (Request $request, Response $response) use ($db): Response {
            [$data] = Schema::validate(Json::body($request), [
                'name' => ['type' => 'str', 'min_length' => 1, 'max_length' => 200, 'validate' => self::stripName('Il nome è obbligatorio.')],
                'event_date' => ['type' => 'date'],
                'form_url' => ['type' => 'url', 'nullable' => true, 'default' => null],
                'playlist_url' => ['type' => 'url', 'nullable' => true, 'default' => null],
                'is_public_current' => ['type' => 'bool', 'default' => false],
                'voting_open' => ['type' => 'bool', 'default' => true],
            ]);
            $id = self::withConflicts(static fn (): int => $db->transaction(static function () use ($db, $data): int {
                if ($data['is_public_current']) {
                    self::archiveOtherCurrent($db, null);
                }

                return $db->insert('confetture', $data);
            }));

            return Json::respond($response, self::read(self::get($db, $id)), 201);
        });

        $app->get('/api/confetture/{confettura_id}', static function (Request $request, Response $response, array $args) use ($db): Response {
            return Json::respond($response, self::read(self::get($db, Params::pathInt($args, 'confettura_id'))));
        });

        $app->patch('/api/confetture/{confettura_id}', static function (Request $request, Response $response, array $args) use ($db): Response {
            $id = Params::pathInt($args, 'confettura_id');
            [$data, $set] = Schema::validate(Json::body($request), [
                'name' => ['type' => 'str', 'min_length' => 1, 'max_length' => 200, 'nullable' => true, 'default' => null, 'validate' => self::stripName('Il nome non può essere vuoto.')],
                'event_date' => ['type' => 'date', 'nullable' => true, 'default' => null],
                'form_url' => ['type' => 'url', 'nullable' => true, 'default' => null],
                'playlist_url' => ['type' => 'url', 'nullable' => true, 'default' => null],
                'is_public_current' => ['type' => 'bool', 'nullable' => true, 'default' => null],
                'voting_open' => ['type' => 'bool', 'nullable' => true, 'default' => null],
            ], after: static function (array $values, array $set): void {
                if ($set === []) {
                    throw new \InvalidArgumentException('Specificare almeno un campo da aggiornare.');
                }
                foreach (['name', 'event_date', 'is_public_current', 'voting_open'] as $field) {
                    if (in_array($field, $set, true) && $values[$field] === null) {
                        throw new \InvalidArgumentException("Il campo '$field' non può essere nullo.");
                    }
                }
            });
            self::get($db, $id);
            $updates = array_intersect_key($data, array_flip($set));
            self::withConflicts(static fn () => $db->transaction(static function () use ($db, $id, $updates): void {
                if (!empty($updates['is_public_current'])) {
                    self::archiveOtherCurrent($db, $id);
                }
                $db->update('confetture', $id, $updates);
            }));

            return Json::respond($response, self::read(self::get($db, $id)));
        });

        $app->delete('/api/confetture/{confettura_id}', static function (Request $request, Response $response, array $args) use ($db): Response {
            $id = Params::pathInt($args, 'confettura_id');
            self::get($db, $id);
            $db->exec('DELETE FROM confetture WHERE id = ?', [$id]);

            return $response->withStatus(204);
        });

        $app->post('/api/confetture/{confettura_id}/publish', static function (Request $request, Response $response, array $args) use ($db): Response {
            $id = Params::pathInt($args, 'confettura_id');
            [$data] = Schema::validate(Json::body($request), [
                'kind' => ['type' => 'literal', 'values' => ['provisional', 'official']],
            ]);

            return Json::respond($response, (new Publishing($db))->create($id, $data['kind']), 201);
        });

        $app->get('/api/confetture/{confettura_id}/snapshots', static function (Request $request, Response $response, array $args) use ($db): Response {
            return Json::respond($response, (new Publishing($db))->list(Params::pathInt($args, 'confettura_id')));
        });

        $app->post('/api/confetture/{confettura_id}/publish-to-site', static function (Request $request, Response $response, array $args) use ($publishToSite): Response {
            return Json::respond($response, $publishToSite(Params::pathInt($args, 'confettura_id')));
        });
    }

    /** @return array<string, mixed> */
    public static function get(Db $db, int $id): array
    {
        $row = $db->one('SELECT * FROM confetture WHERE id = ?', [$id]);
        if ($row === null) {
            throw new HttpError(404, 'Confettura non trovata.');
        }

        return $row;
    }

    /** @param array<string, mixed> $row @return array<string, mixed> */
    public static function read(array $row): array
    {
        return [
            'id' => (int) $row['id'],
            'name' => $row['name'],
            'event_date' => $row['event_date'],
            'form_url' => $row['form_url'],
            'playlist_url' => $row['playlist_url'],
            'is_public_current' => (bool) $row['is_public_current'],
            'voting_open' => (bool) $row['voting_open'],
            'created_at' => Dt::iso($row['created_at']),
            'updated_at' => Dt::iso($row['updated_at']),
        ];
    }

    private static function stripName(string $message): \Closure
    {
        return static function (?string $value) use ($message): ?string {
            if ($value === null) {
                return null;
            }
            $name = trim($value);
            if ($name === '') {
                throw new \InvalidArgumentException($message);
            }

            return $name;
        };
    }

    /** 06 §3: una sola Confettura attuale; segnarne una archivia la precedente. */
    private static function archiveOtherCurrent(Db $db, ?int $keepId): void
    {
        if ($keepId === null) {
            $db->exec('UPDATE confetture SET is_public_current = false WHERE is_public_current = true');
        } else {
            $db->exec('UPDATE confetture SET is_public_current = false WHERE is_public_current = true AND id <> ?', [$keepId]);
        }
    }

    /**
     * @template T
     * @param callable(): T $work
     * @return T
     */
    private static function withConflicts(callable $work): mixed
    {
        try {
            return $work();
        } catch (\PDOException $error) {
            if (($error->errorInfo[1] ?? null) !== 1062) {
                throw $error;
            }
            $message = $error->getMessage();
            $detail = match (true) {
                str_contains($message, 'uq_confetture_single_public_current') => 'Esiste già una Confettura pubblica corrente.',
                str_contains($message, "'confetture.name'") || str_contains($message, "'name'") => 'Esiste già una Confettura con questo nome.',
                default => 'La modifica viola un vincolo del database.',
            };
            throw new HttpError(409, $detail);
        }
    }
}
