<?php

declare(strict_types=1);

namespace App\Auth;

use App\Http\HttpError;
use App\Http\Session;
use App\Http\SessionMiddleware;
use PDO;
use Psr\Http\Message\ResponseInterface;
use Psr\Http\Message\ServerRequestInterface;
use Psr\Http\Server\MiddlewareInterface;
use Psr\Http\Server\RequestHandlerInterface;

/**
 * Accesso admin obbligatorio su tutte le /api/* tranne salute, login e
 * area utenti (/api/public/*), come require_api_auth nel backend Python.
 * Gira dopo il routing: un percorso inesistente risponde 404, non 401.
 */
final class AuthMiddleware implements MiddlewareInterface
{
    public const USER = 'admin_user';

    public function __construct(private readonly PDO $pdo)
    {
    }

    public function process(ServerRequestInterface $request, RequestHandlerInterface $handler): ResponseInterface
    {
        $path = $request->getUri()->getPath();
        $open = !str_starts_with($path, '/api/')
            || $path === '/api/health'
            || $path === '/api/auth/login'
            || str_starts_with($path, '/api/public/');
        if (!$open) {
            $request = $request->withAttribute(self::USER, self::currentUser($this->pdo, $request));
        }

        return $handler->handle($request);
    }

    /** @return array{id: int, username: string, is_active: bool} */
    public static function currentUser(PDO $pdo, ServerRequestInterface $request): array
    {
        /** @var Session $session */
        $session = $request->getAttribute(SessionMiddleware::ATTRIBUTE);
        $userId = $session->get('user_id');
        if (!is_int($userId)) {
            throw new HttpError(401, 'Autenticazione richiesta.');
        }
        $statement = $pdo->prepare('SELECT id, username, is_active FROM users WHERE id = ?');
        $statement->execute([$userId]);
        $user = $statement->fetch();
        if ($user === false || !$user['is_active']) {
            $session->clear();
            throw new HttpError(401, 'Sessione non valida.');
        }

        return ['id' => (int) $user['id'], 'username' => $user['username'], 'is_active' => (bool) $user['is_active']];
    }
}
