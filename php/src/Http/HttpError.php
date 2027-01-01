<?php

declare(strict_types=1);

namespace App\Http;

/** Errore con stato HTTP e messaggio, reso come {"detail": ...} come in FastAPI. */
final class HttpError extends \RuntimeException
{
    public function __construct(public readonly int $status, public readonly mixed $detail)
    {
        parent::__construct(is_string($detail) ? $detail : 'HTTP ' . $status);
    }
}
