<?php

declare(strict_types=1);

namespace App\Console;

use PDO;

/**
 * Backup completo del database in un file SQL compresso, scritto solo in PHP
 * (sull'hosting condiviso `mysqldump` potrebbe non esserci).
 */
final class Backup
{
    public static function create(PDO $pdo, string $directory): string
    {
        if (!is_dir($directory) && !mkdir($directory, 0700, true) && !is_dir($directory)) {
            throw new \RuntimeException("Impossibile creare la cartella dei backup: $directory");
        }
        $stamp = (new \DateTimeImmutable('now', new \DateTimeZone('UTC')))->format('Ymd-His-u');
        $path = sprintf('%s/confetture-%s.sql.gz', rtrim($directory, '/'), $stamp);
        $out = gzopen($path, 'wb9');
        if ($out === false) {
            throw new \RuntimeException("Impossibile scrivere il backup: $path");
        }

        gzwrite($out, "-- Backup Confetture Manager, $stamp UTC\nSET NAMES utf8mb4;\nSET FOREIGN_KEY_CHECKS = 0;\n\n");
        $tables = $pdo->query("SHOW FULL TABLES WHERE Table_type = 'BASE TABLE'")->fetchAll(PDO::FETCH_NUM);
        foreach ($tables as [$table]) {
            $create = $pdo->query("SHOW CREATE TABLE `$table`")->fetch(PDO::FETCH_NUM)[1];
            gzwrite($out, "DROP TABLE IF EXISTS `$table`;\n$create;\n\n");
            $columns = self::insertableColumns($pdo, $table);
            if ($columns === []) {
                continue;
            }
            $list = implode(', ', array_map(static fn (string $c): string => "`$c`", $columns));
            $rows = $pdo->query("SELECT $list FROM `$table`", PDO::FETCH_NUM);
            foreach ($rows as $row) {
                $values = array_map(
                    static fn (mixed $v): string => $v === null ? 'NULL' : (is_int($v) || is_float($v) ? (string) $v : $pdo->quote((string) $v)),
                    $row,
                );
                gzwrite($out, "INSERT INTO `$table` ($list) VALUES (" . implode(', ', $values) . ");\n");
            }
            gzwrite($out, "\n");
        }
        gzwrite($out, "SET FOREIGN_KEY_CHECKS = 1;\n");
        gzclose($out);
        chmod($path, 0600);

        return $path;
    }

    /** Le colonne calcolate (GENERATED) non si possono inserire. @return list<string> */
    private static function insertableColumns(PDO $pdo, string $table): array
    {
        $columns = [];
        foreach ($pdo->query("SHOW COLUMNS FROM `$table`") as $column) {
            if (!str_contains(strtoupper((string) $column['Extra']), 'GENERATED')) {
                $columns[] = $column['Field'];
            }
        }

        return $columns;
    }
}
