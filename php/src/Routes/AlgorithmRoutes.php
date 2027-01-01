<?php

declare(strict_types=1);

namespace App\Routes;

use App\Algorithm\AlgorithmService;
use App\Http\Json;
use App\Http\Params;
use App\Support\Db;
use Psr\Http\Message\ResponseInterface as Response;
use Psr\Http\Message\ServerRequestInterface as Request;
use Slim\App;

/** Esecuzione dell'algoritmo, sorteggio dei pareggi, annulla (routers/algorithm.py). */
final class AlgorithmRoutes
{
    public static function register(App $app, Db $db): void
    {
        $app->post('/api/confetture/{confettura_id}/algorithm/run', static function (Request $request, Response $response, array $args) use ($db): Response {
            $result = (new AlgorithmService($db))->run(Params::pathInt($args, 'confettura_id'));

            return Json::respond($response, AlgorithmService::serialize($result));
        });

        $app->post('/api/confetture/{confettura_id}/algorithm/resolve-ties', static function (Request $request, Response $response, array $args) use ($db): Response {
            $result = (new AlgorithmService($db))->resolveTies(Params::pathInt($args, 'confettura_id'));

            return Json::respond($response, AlgorithmService::serialize($result));
        });

        $app->post('/api/confetture/{confettura_id}/undo', static function (Request $request, Response $response, array $args) use ($db): Response {
            return Json::respond($response, (new AlgorithmService($db))->undo(Params::pathInt($args, 'confettura_id')));
        });
    }
}
