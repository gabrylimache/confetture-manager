<?php

declare(strict_types=1);

namespace App\Routes;

use App\Http\HttpError;
use App\Http\Json;
use App\Http\Params;
use App\Http\Schema;
use App\Support\Db;
use App\Support\Py;
use Psr\Http\Message\ResponseInterface as Response;
use Psr\Http\Message\ServerRequestInterface as Request;
use Slim\App;

/**
 * Gestione degli utenti dell'area pubblica, riservata all'admin
 * (routers/site_users.py): non è sotto /api/public/, quindi AuthMiddleware
 * chiede il login.
 */
final class SiteUserRoutes
{
    public static function register(App $app, Db $db): void
    {
        $app->get('/api/site-users', static function (Request $request, Response $response) use ($db): Response {
            return Json::respond($response, self::read($db));
        });

        $app->patch('/api/site-users/{user_id}', static function (Request $request, Response $response, array $args) use ($db): Response {
            $id = Params::pathInt($args, 'user_id');
            [$data] = Schema::validate(Json::body($request), PublicRoutes::usernameFields());
            $current = $db->value('SELECT username FROM site_users WHERE id = ?', [$id]);
            if ($current === null) {
                throw new HttpError(404, 'Utente non trovato.');
            }
            if ($data['username'] !== $current) {
                self::rename($db, $id, $data['username']);
            }

            return Json::respond($response, self::read($db, $id)[0]);
        });

        $app->delete('/api/site-users/{user_id}', static function (Request $request, Response $response, array $args) use ($db): Response {
            // Voti e assegnazioni restano: il musicista viene solo scollegato (SET NULL).
            if ($db->exec('DELETE FROM site_users WHERE id = ?', [Params::pathInt($args, 'user_id')]) === 0) {
                throw new HttpError(404, 'Utente non trovato.');
            }

            return $response->withStatus(204);
        });
    }

    private static function rename(Db $db, int $id, string $username): void
    {
        if ($db->value('SELECT id FROM site_users WHERE username = ?', [$username]) !== null) {
            throw new HttpError(409, 'Esiste già un utente con questo nome.');
        }
        try {
            $db->transaction(static function () use ($db, $id, $username): void {
                $db->update('site_users', $id, ['username' => $username]);
                // Il musicista prende il nome dall'utente: va rinominato insieme
                // a lui. Gli snapshot già pubblicati restano immutati.
                $db->exec('UPDATE musicians SET full_name = ?, short_name = NULL WHERE site_user_id = ?', [$username, $id]);
            });
        } catch (\PDOException $error) {
            if (($error->errorInfo[1] ?? null) === 1062) {
                throw new HttpError(409, 'Esiste già un musicista con questo nome in una Confettura.');
            }
            throw $error;
        }
    }

    /** @return list<array{id: int, username: string, confetture_count: int, current_votes: int}> */
    private static function read(Db $db, ?int $id = null): array
    {
        // current_votes: voti nella Confettura attuale, per avvisare l'admin.
        $rows = $db->all(
            'SELECT u.id, u.username,
                    (SELECT COUNT(*) FROM musicians m WHERE m.site_user_id = u.id) AS confetture_count,
                    (SELECT COUNT(*) FROM applications a
                       JOIN musicians m ON m.id = a.musician_id
                       JOIN confetture c ON c.id = m.confettura_id
                      WHERE m.site_user_id = u.id AND c.is_public_current = true) AS current_votes
             FROM site_users u' . ($id === null ? '' : ' WHERE u.id = ?'),
            $id === null ? [] : [$id],
        );
        usort($rows, static fn (array $a, array $b): int => [Py::fold($a['username']), (int) $a['id']] <=> [Py::fold($b['username']), (int) $b['id']]);

        return array_map(static fn (array $row): array => [
            'id' => (int) $row['id'],
            'username' => $row['username'],
            'confetture_count' => (int) $row['confetture_count'],
            'current_votes' => (int) $row['current_votes'],
        ], $rows);
    }
}
