<?php

declare(strict_types=1);

// Punto d'ingresso delle API: .htaccess manda qui ogni richiesta /api/*.

use App\AppFactory;
use App\Config;
use App\Database;

$root = dirname(__DIR__);
require $root . '/vendor/autoload.php';

$config = Config::load($root);
$pdo = Database::connect($config->dbDsn, $config->dbUser, $config->dbPassword);
AppFactory::create($config, $pdo)->run();
