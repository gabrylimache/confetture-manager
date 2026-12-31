<?php

declare(strict_types=1);

namespace App\Http;

/**
 * Errore 422 nello stesso formato di FastAPI/Pydantic:
 * {"detail": [{"type", "loc", "msg", "input"}]}.
 */
final class ValidationError extends \RuntimeException
{
    /** @param list<array{type: string, loc: list<string|int>, msg: string, input: mixed}> $errors */
    public function __construct(public readonly array $errors)
    {
        parent::__construct('Dati non validi.');
    }
}
