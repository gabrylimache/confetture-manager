<?php

declare(strict_types=1);

namespace App\Csv;

/** CSV non interpretabile, con la riga del file (services/csv_import.py). */
final class CsvParseError extends \RuntimeException
{
    public function __construct(string $message, public readonly int $lineNumber)
    {
        parent::__construct($message);
    }
}
