# AGENTS.md — istruzioni per l'assistente AI

Progetto: **Confetture Manager**, web app privata per organizzare le assegnazioni musicali dell'evento Confetture. Un solo admin. Windows. Docker per l'esecuzione.
(Se il tuo strumento legge un altro nome di file, copia questo file come `CLAUDE.md` / `.cursorrules` / ecc.)

## Fonti di verità (in ordine)

1. `docs/01-algoritmo.md` — **normativo** per l'algoritmo.
2. `docs/PRD_v2.md` — requisiti (con ID: `IMP-4`, `ALG-2`, `A7`…).
3. `docs/02-architettura-stack-docker.md` — stack e architettura.
4. `docs/03-guida-passo-passo.md` — fasi e criteri di fine fase.

Se trovi una contraddizione o un dubbio: **fermati e chiedi**, non inventare. Non modificare le regole dell'algoritmo per far passare un test: si corregge il codice, oppure si chiede all'utente di cambiare la specifica.

## Stack (non aggiungere dipendenze senza chiedere)

- Backend: Python **3.12.10**, FastAPI, Uvicorn, SQLAlchemy 2.x, Alembic, Pydantic v2 / pydantic-settings, argon2-cffi, ReportLab, pytest, httpx, ruff. Database SQLite.
- Frontend: Vite, React, TypeScript, **Tailwind v4**, **shadcn/ui**, TanStack Query, React Router, @dnd-kit/core + sortable, react-hook-form + zod, sonner, openapi-typescript.
- Un solo processo Uvicorn; in produzione FastAPI serve anche il frontend compilato.
- **Vietati:** CDN a runtime, Redux/Zustand, Next.js, `localStorage` per dati di dominio, `random`, servizi in background, PostgreSQL (per ora).

## Regole di architettura

1. **Tutta la logica di dominio è nel backend.** Il frontend non calcola carichi, stati, validità né classifiche.
2. `GET /api/confetture/{id}/workspace` è la fonte unica dello stato derivato. Il frontend lo invalida dopo ogni mutazione.
3. L'algoritmo (`backend/app/services/algorithm/`) è un **modulo puro**: niente SQLAlchemy, niente FastAPI, niente I/O.
4. Stato derivato (stati brano, carichi, medie, criticità, slot da decidere, liste extra) **si calcola alla lettura, non si salva**.
5. La validazione è **sempre** lato server.
6. I tipi TypeScript delle API si **generano** (`npm run gen:api`), non si scrivono a mano.
7. Ogni connessione SQLite: `PRAGMA foreign_keys=ON`. Alembic con `render_as_batch=True`.
8. Le API non pubbliche richiedono login (sessione a cookie). Solo `/api/public/*` è aperto.

## Regole di dominio da non violare

- Terminologia: si usa **Confettura** (tabelle, variabili, endpoint, classi). "Jam session" mai nel codice.
- Nomi in codice/DB: **inglese**, `snake_case`, senza accenti.
- Un slot ha **un solo** assegnatario (`assignments.instrument_slot_id` UNIQUE).
- Carico di un musicista = numero di **brani distinti**; voce + strumento nello stesso brano = 1 brano, 2 slot.
- Un musicista ha **al massimo uno slot non vocale per brano**; slot vocali illimitati.
- Nessuna casualità, nessun ordinamento nascosto per ID/nome tra candidati; nessun `set` iterato senza ordine esplicito.
- Le assegnazioni **bloccate** non si modificano mai (algoritmo, drag-and-drop, sostituzioni).
- **"Confermato/completo" (brano) ≠ "bloccato" (slot).** Un brano è confermato/completo quando tutti gli slot obbligatori hanno un assegnatario (MUS-6): questo **non** blocca nulla, gli assegnatari restano riassegnabili finché l'admin non blocca esplicitamente il singolo slot. Non usare "confirmed" per lo stato di un'assegnazione bloccata: nello snapshot lo stato per-slot è `locked / tentative / open` (PUB-3).
- Il parser CSV non normalizza gli strumenti in un catalogo globale: le opzioni sono **specifiche del brano** (DOM-6, IMP-11); il mapping colonna→ruolo è scelto dall'admin, non assunto per posizione (IMP §8.1).
- Gli **snapshot** sono immutabili; il PDF si genera solo da uno snapshot.
- Un solo CSV per Confettura; il CSV originale si conserva **nel database**.
- Non normalizzare o correggere automaticamente i nomi dei musicisti né i nomi degli slot.
- Dati privati (e-mail, note admin, «Ci tengo», massimo brani, candidature, CSV) non compaiono mai in snapshot, PDF o API pubbliche.

## Come lavorare

- **Un pezzo alla volta.** Prima di scrivere codice, elenca i file che creerai/modificherai e i test; attendi conferma.
- Scrivi o aggiorna i **test** insieme al codice. Per l'algoritmo: prima i test (T1–T14 in `01` §8), poi il codice.
- Dopo ogni modifica: esegui `pytest` e `ruff check`, e (per il frontend) `npm run build`. Mostra l'esito.
- Modifiche minime: non riformattare né rifattorizzare codice non coinvolto.
- Codice semplice e leggibile prima che "furbo". Commenti in italiano dove la regola di dominio non è ovvia; cita l'ID del requisito (`# ALG-3`).
- Messaggi utente e testi UI in **italiano**.
- Non committare mai `.env`, database, CSV reali, backup. Non inserire dati reali di persone nelle fixture o nei test.
- Se una richiesta richiede una scelta di prodotto non coperta dai documenti, elencala come **domanda** con una proposta di default.

## Comandi utili

```
# backend (da backend/, con venv attivo)
uvicorn app.main:app --reload
pytest
ruff check . && ruff format .
python -m app.cli create-admin | migrate | backup

# frontend (da frontend/)
npm run dev
npm run build
npm run gen:api

# docker (dalla radice)
docker compose up --build
docker compose exec app python -m app.cli create-admin
```

## Definition of Done per ogni fetta

- funziona a mano nel browser (o via Swagger per le API);
- test pertinenti scritti e verdi;
- nessun warning nuovo di ruff/TypeScript;
- nessun requisito del PRD violato (controlla gli ID citati);
- l'utente sa **come verificare** (2–3 passi).
