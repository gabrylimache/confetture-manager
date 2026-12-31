<?php

declare(strict_types=1);

namespace App;

use App\Auth\AuthMiddleware;
use App\Auth\AuthRoutes;
use App\Domain\PublishToSite;
use App\Http\ErrorMiddleware;
use App\Http\Json;
use App\Http\SessionMiddleware;
use App\Routes\AlgorithmRoutes;
use App\Routes\ConfettureRoutes;
use App\Routes\CsvRoutes;
use App\Routes\JsonBackupRoutes;
use App\Routes\NotificationRoutes;
use App\Routes\PdfRoutes;
use App\Routes\PublicRoutes;
use App\Routes\SiteUserRoutes;
use App\Routes\StructureRoutes;
use App\Routes\WorkspaceRoutes;
use App\Support\Db;
use PDO;
use Psr\Http\Message\ResponseInterface as Response;
use Psr\Http\Message\ServerRequestInterface as Request;
use Slim\App;
use Slim\Factory\AppFactory as SlimFactory;

/**
 * Costruisce l'applicazione: stesse rotte /api/* del backend Python.
 * Ordine di esecuzione: sessione → errori → routing → accesso admin → rotta.
 */
final class AppFactory
{
    public static function create(Config $config, PDO $pdo): App
    {
        $app = SlimFactory::create();

        $app->add(new AuthMiddleware($pdo));
        $app->addRoutingMiddleware();
        $app->add(new ErrorMiddleware($app->getResponseFactory()));
        $app->add(new SessionMiddleware($config->secretKey, $config->secureCookies));

        $app->get('/api/health', static fn (Request $request, Response $response): Response => Json::respond($response, ['status' => 'ok']));
        AuthRoutes::register($app, $pdo);

        $db = new Db($pdo);
        ConfettureRoutes::register($app, $db, static fn (int $id): array => (new PublishToSite($db, $config))->publish($id));
        StructureRoutes::register($app, $db);
        PdfRoutes::register($app, $db);
        AlgorithmRoutes::register($app, $db);
        WorkspaceRoutes::register($app, $db);
        NotificationRoutes::register($app, $db);
        PublicRoutes::register($app, $db);
        SiteUserRoutes::register($app, $db);
        CsvRoutes::register($app, $db);
        JsonBackupRoutes::register($app, $db);

        return $app;
    }
}
