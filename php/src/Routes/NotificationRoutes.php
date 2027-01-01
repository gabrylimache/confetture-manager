<?php

declare(strict_types=1);

namespace App\Routes;

use App\Domain\Notifications;
use App\Http\Json;
use App\Http\Schema;
use App\Support\Db;
use Psr\Http\Message\ResponseInterface as Response;
use Psr\Http\Message\ServerRequestInterface as Request;
use Slim\App;

/** Notifiche admin (routers/notifications.py). */
final class NotificationRoutes
{
    public static function register(App $app, Db $db): void
    {
        $app->get('/api/notifications', static function (Request $request, Response $response) use ($db): Response {
            return Json::respond($response, (new Notifications($db))->list());
        });

        $app->post('/api/notifications/read', static function (Request $request, Response $response) use ($db): Response {
            [$data] = Schema::validate(Json::body($request), [
                'notification_ids' => ['type' => 'list', 'max_length' => 500, 'items' => ['type' => 'int'], 'default' => []],
                'song_id' => ['type' => 'int', 'gt' => 0, 'nullable' => true, 'default' => null],
                'confettura_id' => ['type' => 'int', 'gt' => 0, 'nullable' => true, 'default' => null],
                'all' => ['type' => 'bool', 'default' => false],
            ]);
            $marked = (new Notifications($db))->markRead($data['notification_ids'], $data['song_id'], $data['confettura_id'], $data['all']);

            return Json::respond($response, ['marked' => $marked]);
        });
    }
}
