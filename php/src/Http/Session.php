<?php

declare(strict_types=1);

namespace App\Http;

/**
 * Dati di sessione della richiesta, salvati in un cookie firmato
 * (come SessionMiddleware di Starlette): niente file di sessione sul server.
 */
final class Session
{
    private bool $modified = false;

    /** @param array<string, mixed> $data */
    public function __construct(private array $data = [])
    {
    }

    public function get(string $key): mixed
    {
        return $this->data[$key] ?? null;
    }

    public function set(string $key, mixed $value): void
    {
        $this->data[$key] = $value;
        $this->modified = true;
    }

    public function remove(string $key): void
    {
        if (array_key_exists($key, $this->data)) {
            unset($this->data[$key]);
            $this->modified = true;
        }
    }

    public function clear(): void
    {
        if ($this->data !== []) {
            $this->modified = true;
        }
        $this->data = [];
    }

    /** @return array<string, mixed> */
    public function all(): array
    {
        return $this->data;
    }

    public function isModified(): bool
    {
        return $this->modified;
    }
}
