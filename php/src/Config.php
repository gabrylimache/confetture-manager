<?php

declare(strict_types=1);

namespace App;

use Dotenv\Dotenv;

/**
 * Configurazione letta dalle variabili d'ambiente o dal file `.env`
 * nella cartella del backend PHP (fuori dalla cartella pubblica).
 */
final class Config
{
    public function __construct(
        public readonly string $secretKey,
        public readonly string $dbDsn,
        public readonly string $dbUser,
        public readonly string $dbPassword,
        public readonly bool $secureCookies,
        public readonly string $backupDir,
        public readonly string $ghPagesRepo = '',
        public readonly string $ghPagesToken = '',
    ) {
    }

    public static function load(string $root): self
    {
        if (is_file($root . '/.env')) {
            Dotenv::createImmutable($root)->safeLoad();
        }
        $get = static fn (string $key, string $default = ''): string => (string) ($_ENV[$key] ?? getenv($key) ?: $default);

        $secretKey = $get('SECRET_KEY');
        if (strlen($secretKey) < 16) {
            throw new \RuntimeException('SECRET_KEY mancante o troppo corta (almeno 16 caratteri).');
        }

        return new self(
            secretKey: $secretKey,
            dbDsn: $get('DB_DSN'),
            dbUser: $get('DB_USER'),
            dbPassword: $get('DB_PASSWORD'),
            // In produzione (HTTPS) il cookie di sessione deve essere Secure.
            secureCookies: $get('APP_ENV', 'production') === 'production',
            backupDir: $get('BACKUP_DIR', $root . '/var/backups'),
            ghPagesRepo: $get('GH_PAGES_REPO'),
            ghPagesToken: $get('GH_PAGES_TOKEN'),
        );
    }
}
