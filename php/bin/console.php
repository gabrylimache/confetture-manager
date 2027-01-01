<?php

declare(strict_types=1);

/*
 * Comandi di amministrazione (da SSH sull'hosting o in locale):
 *   php bin/console.php migrate        applica le migrazioni (backup prima)
 *   php bin/console.php backup         backup del database
 *   php bin/console.php create-admin   crea un amministratore
 *   php bin/console.php import-sqlite FILE
 *                                     copia il database dell'app Python
 *                                     (confetture.db) nel MySQL vuoto
 */

use App\Auth\Passwords;
use App\Config;
use App\Console\Backup;
use App\Console\Migrator;
use App\Console\SqliteImport;
use App\Database;

require __DIR__ . '/../vendor/autoload.php';

$root = dirname(__DIR__);
$config = Config::load($root);
$pdo = Database::connect($config->dbDsn, $config->dbUser, $config->dbPassword);
$command = $argv[1] ?? '';

switch ($command) {
    case 'migrate':
        $result = (new Migrator($pdo, $root . '/migrations', $config->backupDir))->migrate();
        if ($result['backup'] !== null) {
            echo "Backup: {$result['backup']}\n";
        }
        echo $result['applied'] === []
            ? "Database già aggiornato.\n"
            : 'Migrazioni applicate: ' . implode(', ', $result['applied']) . "\n";
        break;

    case 'backup':
        echo 'Backup: ' . Backup::create($pdo, $config->backupDir) . "\n";
        break;

    case 'create-admin':
        $username = trim((string) readline('Nome utente: '));
        if ($username === '' || mb_strlen($username) > 100) {
            fwrite(STDERR, "Nome utente non valido.\n");
            exit(1);
        }
        echo 'Password (non viene mostrata): ';
        system('stty -echo');
        $password = trim((string) fgets(STDIN));
        system('stty echo');
        echo "\n";
        if (strlen($password) < 8) {
            fwrite(STDERR, "La password deve avere almeno 8 caratteri.\n");
            exit(1);
        }
        $exists = $pdo->prepare('SELECT 1 FROM users WHERE username = ?');
        $exists->execute([$username]);
        if ($exists->fetchColumn()) {
            fwrite(STDERR, "Esiste già un utente con questo nome.\n");
            exit(1);
        }
        $pdo->prepare('INSERT INTO users (username, password_hash, is_active) VALUES (?, ?, true)')
            ->execute([$username, Passwords::hash($password)]);
        echo "Amministratore «{$username}» creato.\n";
        break;

    case 'import-sqlite':
        $file = $argv[2] ?? '';
        if ($file === '') {
            fwrite(STDERR, "Uso: php bin/console.php import-sqlite percorso/confetture.db\n");
            exit(1);
        }
        (new Migrator($pdo, $root . '/migrations', $config->backupDir))->migrate();
        try {
            $counts = (new SqliteImport($pdo))->import($file);
        } catch (RuntimeException $error) {
            fwrite(STDERR, $error->getMessage() . "\n");
            exit(1);
        }
        foreach ($counts as $table => $count) {
            echo str_pad($table, 26) . $count . "\n";
        }
        echo "Import completato.\n";
        break;

    default:
        fwrite(STDERR, "Uso: php bin/console.php migrate|backup|create-admin|import-sqlite FILE\n");
        exit(1);
}
