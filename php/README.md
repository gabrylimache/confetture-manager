# Backend PHP (quello online su IONOS)

Stesse API di `backend/` (Python): ogni modifica alle API o ai PDF va fatta in entrambi.

## Preparare lo zip

1. `cd frontend && npm run build`
2. `php/vendor`: `composer install --no-dev` in `php/`
3. `python php/package.py` → `php/dist/confetture-ionos.zip`, da estrarre in `/public` su IONOS.
   Il `.env` non è nello zip: resta quello del server.

## Provarlo in locale

Estrarre lo zip in una cartella, poi:

    PACKAGE_DIR=/percorso/cartella docker compose -f php/local/docker-compose.yml up -d --build
    docker compose -f php/local/docker-compose.yml exec web php bin/console.php migrate
    docker compose -f php/local/docker-compose.yml exec web php bin/console.php create-admin

`azzera-dati.sql` svuota il database tenendo il login admin.
