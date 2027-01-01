<?php

declare(strict_types=1);

namespace App\Routes;

use App\Domain\JsonBackup;
use App\Domain\Pdf;
use App\Http\Json;
use App\Http\Params;
use App\Http\Schema;
use App\Support\Db;
use Psr\Http\Message\ResponseInterface as Response;
use Psr\Http\Message\ServerRequestInterface as Request;
use Slim\App;

/** Backup JSON di una Confettura (routers/json_backup.py). */
final class JsonBackupRoutes
{
    public static function register(App $app, Db $db): void
    {
        $app->get('/api/confetture/{confettura_id}/export/json', static function (Request $request, Response $response, array $args) use ($db): Response {
            $backup = (new JsonBackup($db))->export(Params::pathInt($args, 'confettura_id'));
            $response->getBody()->write(JsonBackup::encode($backup));

            return $response
                ->withHeader('Content-Type', 'application/json')
                ->withHeader('Content-Disposition', Pdf::contentDisposition(JsonBackup::filename($backup['confettura']['name'])));
        });

        $app->post('/api/confetture/import/json', static function (Request $request, Response $response) use ($db): Response {
            [$data] = Schema::validate(Json::body($request), JsonBackup::requestRules(), forbidExtra: true);
            $id = (new JsonBackup($db))->import($data['backup'], $data['name_override']);

            return Json::respond($response, ConfettureRoutes::read(ConfettureRoutes::get($db, $id)), 201);
        });
    }
}
