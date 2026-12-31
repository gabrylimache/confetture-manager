<?php

declare(strict_types=1);

namespace App\Console;

use PDO;

/**
 * Applica in ordine i file `migrations/NNNN_*.sql` non ancora applicati,
 * registrandoli in `schema_migrations`. Prima di cambiare un database che
 * contiene già tabelle fa un backup (come `python -m app.cli migrate`).
 */
final class Migrator
{
    public function __construct(
        private readonly PDO $pdo,
        private readonly string $migrationsDir,
        private readonly ?string $backupDir = null,
    ) {
    }

    /** @return array{applied: list<string>, backup: ?string} */
    public function migrate(): array
    {
        $this->pdo->exec(
            'CREATE TABLE IF NOT EXISTS schema_migrations (
                version VARCHAR(100) NOT NULL PRIMARY KEY,
                applied_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin',
        );
        $done = $this->pdo->query('SELECT version FROM schema_migrations')->fetchAll(PDO::FETCH_COLUMN);
        $pending = array_values(array_filter(
            $this->files(),
            static fn (string $file): bool => !in_array(basename($file, '.sql'), $done, true),
        ));
        if ($pending === []) {
            return ['applied' => [], 'backup' => null];
        }

        $backup = null;
        $tables = (int) $this->pdo->query(
            "SELECT COUNT(*) FROM information_schema.tables WHERE table_schema = DATABASE() AND table_name <> 'schema_migrations'",
        )->fetchColumn();
        if ($tables > 0 && $this->backupDir !== null) {
            $backup = Backup::create($this->pdo, $this->backupDir);
        }

        $applied = [];
        foreach ($pending as $file) {
            foreach (self::statements((string) file_get_contents($file)) as $statement) {
                $this->pdo->exec($statement);
            }
            $version = basename($file, '.sql');
            $this->pdo->prepare('INSERT INTO schema_migrations (version) VALUES (?)')->execute([$version]);
            $applied[] = $version;
        }

        return ['applied' => $applied, 'backup' => $backup];
    }

    /** @return list<string> */
    private function files(): array
    {
        $files = glob(rtrim($this->migrationsDir, '/') . '/[0-9][0-9][0-9][0-9]_*.sql') ?: [];
        sort($files, SORT_STRING);

        return $files;
    }

    /**
     * Divide un file SQL nelle singole istruzioni: righe di commento tolte,
     * separatore `;` a fine riga (i file di migrazione non hanno `;` nei testi).
     *
     * @return list<string>
     */
    public static function statements(string $sql): array
    {
        $lines = array_filter(
            preg_split('/\R/', $sql) ?: [],
            static fn (string $line): bool => !str_starts_with(ltrim($line), '--'),
        );
        $parts = preg_split('/;\s*$/m', implode("\n", $lines)) ?: [];

        return array_values(array_filter(array_map('trim', $parts), static fn (string $s): bool => $s !== ''));
    }
}
