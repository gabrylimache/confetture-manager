<?php

declare(strict_types=1);

namespace App\Routes;

use App\Domain\Pdf;
use App\Domain\PdfTheme;
use App\Http\Params;
use App\Support\Db;
use Psr\Http\Message\ResponseInterface as Response;
use Psr\Http\Message\ServerRequestInterface as Request;
use Slim\App;

/** PDF dell'ultimo snapshot, lato admin (routers/pdf.py). */
final class PdfRoutes
{
    public static function register(App $app, Db $db): void
    {
        $app->get('/api/confetture/{confettura_id}/pdf', static function (Request $request, Response $response, array $args) use ($db): Response {
            $id = Params::pathInt($args, 'confettura_id');
            $musicianId = Params::query($request, 'musician_id', ['type' => 'int', 'gt' => 0, 'nullable' => true]);
            [$content, $filename] = (new Pdf($db))->latest($id, $musicianId, self::style($request));

            return self::respond($response, $content, $filename);
        });
    }

    /** Versione del PDF: `bw` (predefinita) o `color`. */
    public static function style(Request $request): string
    {
        return Params::query($request, 'style', ['type' => 'literal', 'values' => PdfTheme::STYLES, 'default' => 'bw']);
    }

    public static function respond(Response $response, string $content, string $filename): Response
    {
        $response->getBody()->write($content);

        return $response
            ->withHeader('Content-Type', 'application/pdf')
            ->withHeader('Content-Disposition', Pdf::contentDisposition($filename));
    }
}
