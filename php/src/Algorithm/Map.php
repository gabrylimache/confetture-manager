<?php

declare(strict_types=1);

namespace App\Algorithm;

/**
 * Dizionario con chiavi stringa e ordine di inserimento, come dict di Python.
 * Gli array PHP convertono in intero le chiavi numeriche («12» → 12): qui le
 * chiavi restano sempre stringhe, così i confronti stretti funzionano.
 */
final class Map
{
    /** @var array<string, mixed> chiavi prefissate per evitare la conversione */
    private array $items = [];

    public function set(string $key, mixed $value): void
    {
        $this->items['k' . $key] = $value;
    }

    public function get(string $key): mixed
    {
        return $this->items['k' . $key] ?? null;
    }

    public function has(string $key): bool
    {
        return array_key_exists('k' . $key, $this->items);
    }

    /** @return list<string> */
    public function keys(): array
    {
        return array_map(static fn (string $key): string => substr($key, 1), array_keys($this->items));
    }

    /** @return list<array{0: string, 1: mixed}> */
    public function pairs(): array
    {
        $pairs = [];
        foreach ($this->items as $key => $value) {
            $pairs[] = [substr((string) $key, 1), $value];
        }

        return $pairs;
    }
}
