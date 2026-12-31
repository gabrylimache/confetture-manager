<?php

declare(strict_types=1);

namespace App\Support;

use PDO;

/** Piccole scorciatoie su PDO, con parametri sempre preparati. */
final class Db
{
    public function __construct(public readonly PDO $pdo)
    {
    }

    /** @param array<int|string, mixed> $params @return array<string, mixed>|null */
    public function one(string $sql, array $params = []): ?array
    {
        $statement = $this->run($sql, $params);
        $row = $statement->fetch();

        return $row === false ? null : $row;
    }

    /** @param array<int|string, mixed> $params @return list<array<string, mixed>> */
    public function all(string $sql, array $params = []): array
    {
        return $this->run($sql, $params)->fetchAll();
    }

    /** @param array<int|string, mixed> $params @return list<mixed> */
    public function column(string $sql, array $params = []): array
    {
        return $this->run($sql, $params)->fetchAll(PDO::FETCH_COLUMN);
    }

    /** @param array<int|string, mixed> $params */
    public function value(string $sql, array $params = []): mixed
    {
        $value = $this->run($sql, $params)->fetchColumn();

        return $value === false ? null : $value;
    }

    /** @param array<int|string, mixed> $params */
    public function exec(string $sql, array $params = []): int
    {
        return $this->run($sql, $params)->rowCount();
    }

    /** @param array<string, mixed> $values */
    public function insert(string $table, array $values): int
    {
        $columns = array_keys($values);
        $sql = sprintf(
            'INSERT INTO `%s` (%s) VALUES (%s)',
            $table,
            implode(', ', array_map(static fn (string $c): string => "`$c`", $columns)),
            implode(', ', array_fill(0, count($columns), '?')),
        );
        $this->run($sql, array_map(self::param(...), array_values($values)));

        return (int) $this->pdo->lastInsertId();
    }

    /** @param array<string, mixed> $values */
    public function update(string $table, int $id, array $values): void
    {
        if ($values === []) {
            return;
        }
        $assignments = implode(', ', array_map(static fn (string $c): string => "`$c` = ?", array_keys($values)));
        $this->run("UPDATE `$table` SET $assignments WHERE id = ?", [...array_map(self::param(...), array_values($values)), $id]);
    }

    /** «IN (?, ?, ?)» per una lista di valori (mai vuota: usa NULL). @param list<mixed> $values */
    public static function in(array $values): string
    {
        return $values === [] ? '(NULL)' : '(' . implode(', ', array_fill(0, count($values), '?')) . ')';
    }

    /**
     * @template T
     * @param callable(): T $work
     * @return T
     */
    public function transaction(callable $work): mixed
    {
        if ($this->pdo->inTransaction()) {
            return $work();
        }
        $this->pdo->beginTransaction();
        try {
            $result = $work();
            $this->pdo->commit();

            return $result;
        } catch (\Throwable $error) {
            $this->pdo->rollBack();
            throw $error;
        }
    }

    private static function param(mixed $value): mixed
    {
        return is_bool($value) ? (int) $value : $value;
    }

    /** @param array<int|string, mixed> $params */
    private function run(string $sql, array $params): \PDOStatement
    {
        $statement = $this->pdo->prepare($sql);
        $statement->execute(array_map(self::param(...), $params));

        return $statement;
    }
}
