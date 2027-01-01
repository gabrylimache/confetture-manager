<?php

declare(strict_types=1);

namespace App\Routes;

use App\Domain\SongProposals;
use App\Domain\Workspace;
use App\Domain\WorkspaceMutations;
use App\Http\Json;
use App\Http\Params;
use App\Http\Schema;
use App\Support\Db;
use Psr\Http\Message\ResponseInterface as Response;
use Psr\Http\Message\ServerRequestInterface as Request;
use Slim\App;

/** Workspace admin: lettura e modifiche (routers/workspace.py, workspace_edits.py). */
final class WorkspaceRoutes
{
    public static function register(App $app, Db $db): void
    {
        $mutations = static fn (): WorkspaceMutations => new WorkspaceMutations($db);
        $changed = static fn (Response $response, bool $value): Response => Json::respond($response, ['changed' => $value]);

        $app->get('/api/confetture/{confettura_id}/workspace', static function (Request $request, Response $response, array $args) use ($db): Response {
            return Json::respond($response, (new Workspace($db))->read(Params::pathInt($args, 'confettura_id')));
        });

        $app->patch('/api/songs/{song_id}', static function (Request $request, Response $response, array $args) use ($mutations, $changed): Response {
            $songId = Params::pathInt($args, 'song_id');
            [$data, $set] = Schema::validate(Json::body($request), [
                'title' => ['type' => 'str', 'min_length' => 1, 'max_length' => 2000, 'nullable' => true, 'default' => null, 'validate' => self::stripped('Il titolo del brano non può essere vuoto.')],
                'tonality' => ['type' => 'str', 'max_length' => 50, 'nullable' => true, 'default' => null],
                'public_notes' => ['type' => 'str', 'max_length' => 10000, 'default' => ''],
                'admin_notes' => ['type' => 'str', 'max_length' => 10000, 'default' => ''],
                'is_hidden' => ['type' => 'bool', 'nullable' => true, 'default' => null],
            ], forbidExtra: true);

            return $changed($response, $mutations()->updateSong($songId, array_intersect_key($data, array_flip($set))));
        });

        $app->post('/api/applications', static function (Request $request, Response $response) use ($mutations): Response {
            [$data] = Schema::validate(Json::body($request), [
                'musician_id' => ['type' => 'int', 'gt' => 0],
                'instrument_slot_id' => ['type' => 'int', 'gt' => 0],
            ], forbidExtra: true);

            return Json::respond($response, $mutations()->addApplication($data['musician_id'], $data['instrument_slot_id']), 201);
        });

        $app->patch('/api/confetture/{confettura_id}/songs/order', static function (Request $request, Response $response, array $args) use ($mutations, $changed): Response {
            $id = Params::pathInt($args, 'confettura_id');
            [$data] = Schema::validate(Json::body($request), [
                'ordered_song_ids' => ['type' => 'list', 'min_length' => 1, 'items' => ['type' => 'int']],
            ], forbidExtra: true);

            return $changed($response, $mutations()->reorder($id, $data['ordered_song_ids']));
        });

        $app->post('/api/confetture/{confettura_id}/assignments/lock-complete', static function (Request $request, Response $response, array $args) use ($mutations): Response {
            return Json::respond($response, ['locked_count' => $mutations()->lockCompleteSongs(Params::pathInt($args, 'confettura_id'))]);
        });

        $app->post('/api/songs/{song_id}/slots', static function (Request $request, Response $response, array $args) use ($mutations): Response {
            $songId = Params::pathInt($args, 'song_id');
            [$data] = Schema::validate(Json::body($request), self::slotCreateFields(), forbidExtra: true);

            return Json::respond($response, $mutations()->addSlots($songId, [$data])[0], 201);
        });

        $app->post('/api/songs/{song_id}/slots/batch', static function (Request $request, Response $response, array $args) use ($mutations): Response {
            $songId = Params::pathInt($args, 'song_id');
            [$data] = Schema::validate(Json::body($request), [
                'slots' => ['type' => 'list', 'min_length' => 1, 'max_length' => 50, 'items' => ['type' => 'object', 'forbid_extra' => true, 'fields' => self::slotCreateFields()]],
            ], forbidExtra: true);

            return Json::respond($response, $mutations()->addSlots($songId, $data['slots']), 201);
        });

        $app->patch('/api/slots/{slot_id}', static function (Request $request, Response $response, array $args) use ($mutations, $changed): Response {
            $slotId = Params::pathInt($args, 'slot_id');
            [$data, $set] = Schema::validate(Json::body($request), [
                'display_name' => ['type' => 'str', 'min_length' => 1, 'max_length' => 500, 'nullable' => true, 'default' => null, 'validate' => self::stripped('Il nome dello slot è obbligatorio.')],
                'admin_notes' => ['type' => 'str', 'max_length' => 10000, 'nullable' => true, 'default' => null],
                'is_required' => ['type' => 'bool', 'nullable' => true, 'default' => null],
            ], forbidExtra: true);

            return $changed($response, $mutations()->updateSlot($slotId, array_intersect_key($data, array_flip($set))));
        });

        $app->post('/api/assignments', static function (Request $request, Response $response) use ($mutations): Response {
            [$data] = Schema::validate(Json::body($request), [
                'instrument_slot_id' => ['type' => 'int', 'gt' => 0],
                'musician_id' => ['type' => 'int', 'gt' => 0],
                'allow_double_role' => ['type' => 'bool', 'default' => false],
                'allow_non_candidate' => ['type' => 'bool', 'default' => false],
            ], forbidExtra: true);

            return Json::respond($response, $mutations()->assign($data), 201);
        });

        $app->post('/api/assignments/move', static function (Request $request, Response $response) use ($mutations, $changed): Response {
            [$data] = Schema::validate(Json::body($request), [
                'source_slot_id' => ['type' => 'int', 'gt' => 0],
                'target_slot_id' => ['type' => 'int', 'gt' => 0],
                'allow_double_role' => ['type' => 'bool', 'default' => false],
            ], forbidExtra: true);

            return $changed($response, $mutations()->move($data));
        });

        foreach (['lock' => true, 'unlock' => false] as $action => $locked) {
            $app->post("/api/assignments/{assignment_id}/$action", static function (Request $request, Response $response, array $args) use ($mutations, $locked): Response {
                return Json::respond($response, $mutations()->setLocked(Params::pathInt($args, 'assignment_id'), $locked));
            });
        }

        $app->delete('/api/assignments/{assignment_id}', static function (Request $request, Response $response, array $args) use ($mutations): Response {
            $mutations()->unassign(Params::pathInt($args, 'assignment_id'));

            return $response->withStatus(204);
        });

        $app->post('/api/songs/{song_id}/proposal/accept', static function (Request $request, Response $response, array $args) use ($db, $changed): Response {
            (new SongProposals($db))->accept(Params::pathInt($args, 'song_id'));

            return $changed($response, true);
        });

        $app->post('/api/songs/{song_id}/proposal/reject', static function (Request $request, Response $response, array $args) use ($db, $changed): Response {
            $songId = Params::pathInt($args, 'song_id');
            // Corpo facoltativo: senza motivo si può non mandare nulla.
            $hasBody = trim((string) $request->getBody()) !== '';
            [$data] = Schema::validate($hasBody ? Json::body($request) : [], [
                'reason' => ['type' => 'str', 'max_length' => 500, 'default' => ''],
            ], forbidExtra: true);
            (new SongProposals($db))->reject($songId, $data['reason']);

            return $changed($response, true);
        });

        $app->get('/api/songs/{song_id}/delete-impact', static function (Request $request, Response $response, array $args) use ($mutations): Response {
            return Json::respond($response, $mutations()->songDeleteImpact(Params::pathInt($args, 'song_id')));
        });

        $app->delete('/api/songs/{song_id}', static function (Request $request, Response $response, array $args) use ($mutations): Response {
            $mutations()->deleteSong(Params::pathInt($args, 'song_id'));

            return $response->withStatus(204);
        });

        $app->get('/api/slots/{slot_id}/delete-impact', static function (Request $request, Response $response, array $args) use ($mutations): Response {
            return Json::respond($response, $mutations()->slotDeleteImpact(Params::pathInt($args, 'slot_id')));
        });

        $app->delete('/api/slots/{slot_id}', static function (Request $request, Response $response, array $args) use ($mutations): Response {
            $mutations()->deleteSlot(Params::pathInt($args, 'slot_id'));

            return $response->withStatus(204);
        });
    }

    /** @return array<string, array<string, mixed>> */
    private static function slotCreateFields(): array
    {
        return [
            'display_name' => ['type' => 'str', 'min_length' => 1, 'max_length' => 500, 'validate' => self::stripped('Il nome dello slot è obbligatorio.')],
            'family' => ['type' => 'str', 'min_length' => 1, 'max_length' => 100, 'nullable' => true, 'default' => null, 'validate' => static function (?string $value): ?string {
                if ($value === null) {
                    return null;
                }

                return trim($value) === '' ? null : trim($value);
            }],
            'is_required' => ['type' => 'bool', 'nullable' => true, 'default' => null],
        ];
    }

    private static function stripped(string $message): \Closure
    {
        return static function (?string $value) use ($message): ?string {
            if ($value === null) {
                return null;
            }
            $trimmed = trim($value);
            if ($trimmed === '') {
                throw new \InvalidArgumentException($message);
            }

            return $trimmed;
        };
    }
}
