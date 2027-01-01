<?php

declare(strict_types=1);

namespace App\Http;

use Psr\Http\Message\ResponseInterface;
use Psr\Http\Message\ServerRequestInterface;

final class Json
{
    public const FLAGS = JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES | JSON_PRESERVE_ZERO_FRACTION | JSON_THROW_ON_ERROR;

    public static function respond(ResponseInterface $response, mixed $data, int $status = 200): ResponseInterface
    {
        $response->getBody()->write(json_encode($data, self::FLAGS));

        return $response->withStatus($status)->withHeader('Content-Type', 'application/json');
    }

    /**
     * Legge il corpo JSON come FastAPI: JSON non valido o corpo mancante
     * diventano errori 422.
     *
     * La forma (oggetto, lista) la controlla Schema::validate.
     */
    public static function body(ServerRequestInterface $request): mixed
    {
        $raw = (string) $request->getBody();
        if (trim($raw) === '') {
            throw new ValidationError([[
                'type' => 'missing', 'loc' => ['body'], 'msg' => 'Field required', 'input' => null,
            ]]);
        }
        try {
            $data = json_decode($raw, true, 512, JSON_THROW_ON_ERROR);
        } catch (\JsonException $error) {
            throw new ValidationError([[
                'type' => 'json_invalid', 'loc' => ['body', 0], 'msg' => 'JSON decode error',
                'input' => new \stdClass(), 'ctx' => ['error' => $error->getMessage()],
            ]]);
        }
        return $data;
    }
}
