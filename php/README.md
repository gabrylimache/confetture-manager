# Backend PHP (quello online su IONOS)

Stesse API di `backend/` (Python): ogni modifica alle API o ai PDF va fatta in entrambi.

## Preparare lo zip

1. `cd frontend && npm run build`
2. `php/vendor`: `composer install --no-dev` in `php/`
3. `python php/package.py` → `php/dist/confetture-ionos.zip`, da estrarre in `/public` su IONOS.
   Il `.env` non è nello zip: resta quello del server.

Per un aggiornamento: `python php/package.py --da ULTIMO_ZIP_CARICATO.zip` crea
`confetture-aggiornamento.zip` con i soli file cambiati. I dati stanno in MySQL:
estrarre lo zip non li tocca.

## Provarlo in locale

Estrarre lo zip in una cartella, poi:

    PACKAGE_DIR=/percorso/cartella docker compose -f php/local/docker-compose.yml up -d --build
    docker compose -f php/local/docker-compose.yml exec web php bin/console.php migrate
    docker compose -f php/local/docker-compose.yml exec web php bin/console.php create-admin

`azzera-dati.sql` svuota il database tenendo il login admin.
