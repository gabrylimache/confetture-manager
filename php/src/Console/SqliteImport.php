<?php

declare(strict_types=1);

namespace App\Console;

use PDO;

/**
 * Copia l'intero database SQLite del backend Python in MySQL, con gli stessi
 * ID (docs/07 §8). Il database di destinazione deve essere migrato e vuoto.
 * Al contrario del backup JSON per Confettura, porta anche utenti dell'area
 * pubblica e loro collegamento ai musicisti, admin, accessi e notifiche.
 */
final class SqliteImport
{
    /** Ultima migrazione Alembic del backend Python (backend/alembic/versions). */
    public const ALEMBIC_HEAD = '0011';

    /** Ordine compatibile con le chiavi esterne (come migrations/0001_schema.sql). */
    public const TABLES = [
        'confetture', 'site_users', 'users', 'admin_access_logs', 'imports', 'published_snapshots', 'undo_states',
        'musicians', 'admin_notifications', 'songs', 'admin_notification_songs', 'admin_preferences',
        'application_comments', 'instrument_slots', 'musician_favorite_songs', 'applications', 'assignments',
    ];

    public function __construct(private readonly PDO $mysql)
    {
    }

    /** @return array<string, int> righe copiate per tabella */
    public function import(string $sqliteFile): array
    {
        if (!is_file($sqliteFile)) {
            throw new \RuntimeException("File non trovato: $sqliteFile");
        }
        $sqlite = new PDO('sqlite:' . $sqliteFile, null, null, [
            PDO::ATTR_ERRMODE => PDO::ERRMODE_EXCEPTION,
            PDO::ATTR_DEFAULT_FETCH_MODE => PDO::FETCH_ASSOC,
        ]);
        $version = $sqlite->query("SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'alembic_version'")->fetchColumn()
            ? $sqlite->query('SELECT version_num FROM alembic_version')->fetchColumn()
            : null;
        if ($version !== self::ALEMBIC_HEAD) {
            throw new \RuntimeException(sprintf(
                'Il database SQLite è alla migrazione %s, serve la %s: aggiorna prima l\'app Python (python -m app.cli migrate).',
                $version === null || $version === false ? 'sconosciuta' : $version,
                self::ALEMBIC_HEAD,
            ));
        }
        foreach (self::TABLES as $table) {
            if ((int) $this->mysql->query("SELECT COUNT(*) FROM `$table`")->fetchColumn() > 0) {
                throw new \RuntimeException("Il database MySQL non è vuoto (tabella $table): l'import va fatto su un database nuovo.");
            }
        }

        $counts = [];
        $this->mysql->beginTransaction();
        try {
            foreach (self::TABLES as $table) {
                $counts[$table] = $this->copy($sqlite, $table);
            }
            $this->mysql->commit();
        } catch (\Throwable $error) {
            $this->mysql->rollBack();
            throw $error;
        }
        foreach (self::TABLES as $table) {
            $copied = (int) $this->mysql->query("SELECT COUNT(*) FROM `$table`")->fetchColumn();
            if ($copied !== $counts[$table]) {
                throw new \RuntimeException("Conteggio diverso nella tabella $table: $copied invece di {$counts[$table]}.");
            }
        }

        return $counts;
    }

    private function copy(PDO $sqlite, string $table): int
    {
        $columns = $this->mysql->prepare(
            "SELECT column_name FROM information_schema.columns
             WHERE table_schema = DATABASE() AND table_name = ? AND generation_expression = ''
             ORDER BY ordinal_position",
        );
        $columns->execute([$table]);
        $target = $columns->fetchAll(PDO::FETCH_COLUMN);
        $source = array_column($sqlite->query("PRAGMA table_info(\"$table\")")->fetchAll(), 'name');
        $missing = array_diff($target, $source);
        $extra = array_diff($source, $target);
        if ($missing !== [] || $extra !== []) {
            throw new \RuntimeException("Colonne diverse nella tabella $table: mancano [" . implode(', ', $missing) . '], in più [' . implode(', ', $extra) . '].');
        }
        $list = implode(', ', array_map(static fn (string $c): string => "`$c`", $target));
        $insert = $this->mysql->prepare("INSERT INTO `$table` ($list) VALUES (" . implode(', ', array_fill(0, count($target), '?')) . ')');
        $order = in_array('id', $target, true) ? ' ORDER BY id' : '';
        $rows = $sqlite->query('SELECT ' . implode(', ', array_map(static fn (string $c): string => "\"$c\"", $target)) . " FROM \"$table\"$order");
        $count = 0;
        foreach ($rows as $row) {
            $insert->execute(array_map(self::value(...), array_values($row)));
            $count++;
        }

        return $count;
    }

    /** Date e ore di SQLAlchemy («T» o spazio, fuso eventuale scartato come fa SQLite). */
    private static function value(mixed $value): mixed
    {
        if (is_string($value) && preg_match('/^(\d{4}-\d{2}-\d{2})[T ](\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?)(?:Z|[+-]\d{2}:?\d{2})?$/', $value, $m) === 1) {
            return $m[1] . ' ' . $m[2];
        }

        return $value;
    }
}
