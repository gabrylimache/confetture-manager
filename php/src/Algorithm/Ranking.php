<?php

declare(strict_types=1);

namespace App\Algorithm;

/** Chiavi K1–K8 condivise dalle fasi (services/algorithm/ranking.py). */
final class Ranking
{
    /**
     * Rango nell'ordine normativo (docs/01-algoritmo.md §3). La frazione
     * K6 resta esatta: [numeratore, denominatore] di -carico/candidature.
     *
     * @param array<string, mixed> $musician
     * @return array{0: bool, 1: bool, 2: bool, 3: bool, 4: int, 5: array{0: int, 1: int}, 6: int, 7: int}
     */
    public static function rank(array $musician, string $songId, int $load, int $apps, int $alternatives, int $floor): array
    {
        return [
            in_array($songId, $musician['preferred_song_ids'], true),
            $musician['max_songs'] === null || $load < $musician['max_songs'],
            $load < min($apps, $floor),
            in_array($songId, $musician['favorite_song_ids'], true),
            -$load,
            $apps ? [-$load, $apps] : [0, 1],
            -$alternatives,
            -$musician['previous_load'],
        ];
    }

    /** Confronto lessicografico di due ranghi (come le tuple di Python). */
    public static function compare(array $a, array $b): int
    {
        foreach ($a as $index => $value) {
            $other = $b[$index];
            $cmp = $index === 5 ? $value[0] * $other[1] <=> $other[0] * $value[1] : $value <=> $other;
            if ($cmp !== 0) {
                return $cmp;
            }
        }

        return 0;
    }

    /**
     * @param list<string> $candidates
     * @param array<array-key, mixed> $musicians
     * @param array<string, int> $loads
     * @param array<string, int> $apps
     * @param array<string, int> $alternatives
     * @return list<array{0: array<int, mixed>, 1: string}>
     */
    private static function ranked(array $candidates, array $musicians, string $songId, array $loads, array $apps, array $alternatives, int $floor): array
    {
        return array_map(
            static fn (string $id): array => [self::rank($musicians[$id], $songId, $loads[$id], $apps[$id], $alternatives[$id], $floor), $id],
            $candidates,
        );
    }

    /**
     * Tutti i candidati pari al primo posto, senza scegliere tra pari (ALG-2).
     *
     * @param list<string> $candidates
     * @param array<array-key, mixed> $musicians
     * @return list<string>
     */
    public static function top(array $candidates, array $musicians, string $songId, array $loads, array $apps, array $alternatives, int $floor): array
    {
        $ranked = self::ranked($candidates, $musicians, $songId, $loads, $apps, $alternatives, $floor);
        $best = $ranked[0][0];
        foreach ($ranked as [$rank]) {
            if (self::compare($rank, $best) > 0) {
                $best = $rank;
            }
        }

        return array_values(array_map(
            static fn (array $pair): string => $pair[1],
            array_filter($ranked, static fn (array $pair): bool => self::compare($pair[0], $best) === 0),
        ));
    }

    /**
     * Spiega in una riga quale chiave ha separato il vincitore dal secondo (§3).
     *
     * @param list<string> $candidates
     * @param array<array-key, mixed> $musicians
     */
    public static function reason(string $winner, array $candidates, array $musicians, string $songId, array $loads, array $apps, array $alternatives, int $floor): string
    {
        $ranked = self::ranked($candidates, $musicians, $songId, $loads, $apps, $alternatives, $floor);
        $winnerRank = null;
        $others = [];
        foreach ($ranked as [$rank, $id]) {
            if ($id === $winner) {
                $winnerRank ??= $rank;
            } else {
                $others[] = [$rank, $id];
            }
        }
        if ($others === []) {
            return 'Unico candidato disponibile.';
        }
        [$runnerRank, $runner] = $others[0];
        foreach ($others as [$rank, $id]) {
            $cmp = self::compare($rank, $runnerRank);
            if ($cmp > 0 || ($cmp === 0 && strcmp($id, $runner) > 0)) {
                [$runnerRank, $runner] = [$rank, $id];
            }
        }
        $key = 0;
        foreach ($winnerRank as $index => $value) {
            $other = $runnerRank[$index];
            $equal = $index === 5 ? $value[0] * $other[1] === $other[0] * $value[1] : $value === $other;
            if (!$equal) {
                $key = $index;
                break;
            }
        }
        $wLoad = $loads[$winner];
        $rLoad = $loads[$runner];

        return match ($key) {
            0 => 'Preferenza dell’admin per questo brano.',
            1 => 'Gli altri candidati hanno già raggiunto il loro massimo di brani.',
            2 => "Era sotto il minimo di $floor brani ($wLoad assegnati).",
            3 => 'Ha segnato «Ci tengo» su questo brano.',
            4 => "Meno brani assegnati: $wLoad contro $rLoad.",
            5 => "Quota più bassa di brani ottenuti: $wLoad/{$apps[$winner]} contro $rLoad/{$apps[$runner]}.",
            6 => "Meno alternative libere: {$alternatives[$winner]} contro {$alternatives[$runner]}.",
            default => "Ha suonato meno nella Confettura precedente: {$musicians[$winner]['previous_load']} contro {$musicians[$runner]['previous_load']} brani.",
        };
    }
}
