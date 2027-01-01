<?php

declare(strict_types=1);

namespace App\Http;

use Psr\Http\Message\ServerRequestInterface;

/** Parametri di percorso e di query validati come in FastAPI. */
final class Params
{
    /** @param array<string, string> $args */
    public static function pathInt(array $args, string $name): int
    {
        return Schema::value($args[$name] ?? null, ['type' => 'int'], ['path', $name]);
    }

    /** @param array<string, mixed> $rule */
    public static function query(ServerRequestInterface $request, string $name, array $rule): mixed
    {
        $query = $request->getQueryParams();
        if (!array_key_exists($name, $query)) {
            if ($rule['required'] ?? false) {
                throw new ValidationError([['type' => 'missing', 'loc' => ['query', $name], 'msg' => 'Field required', 'input' => null]]);
            }

            return $rule['default'] ?? null;
        }

        return Schema::value($query[$name], $rule, ['query', $name]);
    }
}
