<?php

declare(strict_types=1);

namespace App\Auth;

use App\Http\HttpError;
use App\Http\Json;
use App\Http\Schema;
use App\Http\Session;
use App\Http\SessionMiddleware;
use App\Support\Clock;
use PDO;
use Psr\Http\Message\ResponseInterface as Response;
use Psr\Http\Message\ServerRequestInterface as Request;
use Slim\App;

/** /api/auth: login, logout e utente corrente (routers/auth.py). */
final class AuthRoutes
{
    public static function register(App $app, PDO $pdo): void
    {
        $app->post('/api/auth/login', static function (Request $request, Response $response) use ($pdo): Response {
            [$data] = Schema::validate(Json::body($request), [
                'username' => ['type' => 'str', 'min_length' => 1, 'max_length' => 100],
                'password' => ['type' => 'str', 'min_length' => 1],
            ]);
            $username = $data['username'];
            $password = $data['password'];

            $statement = $pdo->prepare('SELECT id, username, password_hash, is_active FROM users WHERE username = ?');
            $statement->execute([$username]);
            $user = $statement->fetch();
            $authenticated = $user !== false && Passwords::verify((string) $password, $user['password_hash']);

            if (!$authenticated || !$user['is_active']) {
                self::recordAccess($pdo, $request, 'login_fail', (string) $username);
                throw new HttpError(401, 'Nome utente o password non validi.');
            }

            $pdo->beginTransaction();
            if (Passwords::needsRehash($user['password_hash'])) {
                $pdo->prepare('UPDATE users SET password_hash = ? WHERE id = ?')
                    ->execute([Passwords::hash((string) $password), $user['id']]);
            }
            $pdo->prepare('UPDATE users SET last_login_at = ? WHERE id = ?')->execute([Clock::nowUtc(), $user['id']]);
            self::recordAccess($pdo, $request, 'login_ok', (string) $username, (int) $user['id']);
            $pdo->commit();

            $session = self::session($request);
            $session->clear();
            $session->set('user_id', (int) $user['id']);

            return Json::respond($response, ['id' => (int) $user['id'], 'username' => $user['username']]);
        });

        $app->post('/api/auth/logout', static function (Request $request, Response $response) use ($pdo): Response {
            $user = $request->getAttribute(AuthMiddleware::USER);
            self::recordAccess($pdo, $request, 'logout', $user['username'], $user['id']);
            self::session($request)->clear();

            return $response->withStatus(204);
        });

        $app->get('/api/auth/me', static function (Request $request, Response $response): Response {
            $user = $request->getAttribute(AuthMiddleware::USER);

            return Json::respond($response, ['id' => $user['id'], 'username' => $user['username']]);
        });
    }

    private static function session(Request $request): Session
    {
        return $request->getAttribute(SessionMiddleware::ATTRIBUTE);
    }

    private static function recordAccess(PDO $pdo, Request $request, string $event, string $username, ?int $userId = null): void
    {
        $ip = $request->getServerParams()['REMOTE_ADDR'] ?? null;
        $pdo->prepare(
            'INSERT INTO admin_access_logs (user_id, username_attempted, event, ip_address, at) VALUES (?, ?, ?, ?, ?)',
        )->execute([$userId, $username, $event, $ip, Clock::nowUtc()]);
    }
}
