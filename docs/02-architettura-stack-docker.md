# Architettura, stack e Docker

## 1. Principio guida

**Poche tecnologie, tutte mainstream, tutte molto conosciute dagli assistenti AI.** Ogni strumento in più è un punto in cui l'AI può sbagliare e tu non sai correggere. Quindi: niente Redux, niente ORM alternativi, niente framework full-stack, niente microservizi.

## 2. Lo stack (definitivo per l'MVP)

### Backend (cartella `backend/`)

| Cosa | Scelta | Note |
|---|---|---|
| Linguaggio | **Python 3.12.10** | fissato |
| Web framework | **FastAPI** + **Uvicorn** | un solo processo |
| Database | **SQLite** (WAL) | `PRAGMA foreign_keys=ON` a ogni connessione |
| ORM | **SQLAlchemy 2.x** (stile tipizzato) | |
| Migrazioni | **Alembic** (`render_as_batch=True` per SQLite) | backup automatico prima di migrare |
| Validazione | **Pydantic v2** + `pydantic-settings` | config da `.env` |
| Password | **argon2-cffi** | |
| Sessione | cookie firmato (`SessionMiddleware` di Starlette) | `HttpOnly`, `SameSite=Lax` |
| PDF | **ReportLab** | |
| Test | **pytest** (+ `httpx` per le API) | |
| Qualità | **ruff** (lint + format) | un solo tool |

### Frontend (cartella `frontend/`)

| Cosa | Scelta | Perché |
|---|---|---|
| Build | **Vite** + **React** + **TypeScript** | shadcn/ui richiede React |
| Stile | **Tailwind CSS v4** | richiesto da shadcn/ui |
| Componenti | **shadcn/ui** (Radix UI sotto) | il codice dei componenti è **copiato nel progetto**: lo possiedi e lo modifichi |
| Dati dal server | **TanStack Query** | cache + invalidazione dopo ogni modifica |
| Routing | **React Router** | poche pagine |
| Drag-and-drop | **@dnd-kit/core** + **@dnd-kit/sortable** | accessibile, molto usato con shadcn |
| Form | **react-hook-form** + **zod** | integrati con i componenti shadcn `Form` |
| Notifiche | **sonner** (toast di shadcn) | |
| Tipi API | **openapi-typescript** | genera i tipi dallo schema di FastAPI |

Requisiti Node: **20.19+ oppure 22.12+** (richiesti da Vite). Usa **Node 22 LTS**.

> Verificato (docs shadcn/Vite): il percorso ufficiale è `npm create vite@latest` (React + TypeScript) → installa `tailwindcss @tailwindcss/vite` → alias `@/*` → `npx shadcn@latest init`. Nessun file `tailwind.config.js` con Tailwind v4: il tema sta nel CSS.

### Cosa NON usare (e perché)

Next.js (serve un server Node in più) · Redux/Zustand (TanStack Query basta) · Docker Compose con più servizi (un solo container) · PostgreSQL nell'MVP · Celery/Redis (nessun lavoro in background) · CDN a runtime (l'app deve funzionare offline).

## 3. Architettura

```
                Browser (React + shadcn/ui)
                        │  JSON via /api
                        ▼
   ┌───────────────  FastAPI (un solo processo)  ───────────────┐
   │  routers/   → validazione input, permessi                   │
   │  services/  → logica di dominio                             │
   │     algorithm/ (puro, senza DB)   csv_import/   snapshot/   │
   │     pdf/    json_backup/   workspace (stato derivato)       │
   │  models/    → SQLAlchemy         db.py → SQLite (file)      │
   │  serve anche i file statici del frontend compilato          │
   └─────────────────────────────────────────────────────────────┘
```

**Regole d'oro (da mettere in `AGENTS.md`):**

1. **Tutta la logica di dominio sta nel backend.** Il frontend mostra e invia comandi; non ricalcola carichi, stati o validità.
2. **Una sola fonte per lo stato derivato:** `GET /api/confetture/{id}/workspace` restituisce tutto ciò che serve alla schermata (brani, slot, assegnazioni, stati, analytics, slot da decidere, liste extra). Dopo ogni modifica il frontend invalida quella query.
3. **L'algoritmo è un modulo puro** (nessun accesso al DB): input dataclass → output dataclass. Si testa in millisecondi.
4. **I tipi TypeScript si generano**, non si scrivono a mano (`npm run gen:api`). Se cambia un endpoint, si rigenera e il compilatore mostra cosa rompersi.
5. **Il server valida sempre**, anche se il frontend ha già impedito l'azione.

### Struttura del repository

```
confetture-manager/
├─ AGENTS.md                     ← istruzioni per l'AI
├─ README.md
├─ docs/                         ← PRD_v2, 00…03
├─ backend/
│  ├─ app/
│  │  ├─ main.py  config.py  db.py  cli.py  security.py
│  │  ├─ models/  schemas/  routers/
│  │  └─ services/ (algorithm/, csv_import/, snapshot/, pdf/, backup/, workspace/)
│  ├─ alembic/  alembic.ini
│  ├─ tests/    (fixtures in tests/fixtures/)
│  └─ requirements.txt  requirements-dev.txt
├─ frontend/                     ← progetto Vite
├─ apps-script/export-form-structure.gs
├─ Dockerfile  docker-compose.yml  .dockerignore
├─ .env.example  .gitignore  .gitattributes
└─ start.bat  stop.bat  backup.bat  dev.bat
```

**Perché una sola immagine, un solo container:** in produzione FastAPI serve sia `/api` sia i file compilati del frontend. Un processo Uvicorn, come da tuo requisito.

### Snippet chiave: servire il frontend da FastAPI

Il classico errore è far rispondere 404 al refresh di una pagina React. La soluzione: montare `/assets` e rispondere con `index.html` a tutto ciò che non è `/api`.

```python
# backend/app/main.py (schema)
from pathlib import Path
from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

STATIC = Path(__file__).resolve().parent.parent / "static"   # nel container: /app/static
app = FastAPI(title="Confetture Manager")
# … include_router(...) per /api …

if STATIC.exists():
    app.mount("/assets", StaticFiles(directory=STATIC / "assets"), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str):
        if full_path.startswith("api/"):
            from fastapi import HTTPException
            raise HTTPException(404)
        candidate = STATIC / full_path
        return FileResponse(candidate if candidate.is_file() else STATIC / "index.html")
```

Durante lo sviluppo Vite gira da solo su `:5173` e fa da **proxy** verso `:8000` per `/api` (`server.proxy` in `vite.config.ts`): nessun problema di CORS.

## 4. Docker: la risposta onesta

**Domanda:** ha senso containerizzare tutto con Docker Desktop su Windows, o complica?

**Risposta breve:** **sì per eseguire e distribuire, no per sviluppare giorno per giorno.** Con un avvertimento su SQLite.

### Cosa comporta Docker Desktop su Windows (verificato sulla documentazione ufficiale)

- richiede **WSL 2** attivo e la virtualizzazione abilitata nel BIOS/UEFI; le docs attuali indicano almeno **8 GB di RAM**;
- è **gratuito** per uso personale, formazione e piccole realtà (meno di 250 dipendenti *e* meno di 10 milioni di dollari di ricavi); serve un abbonamento solo per uso professionale in aziende più grandi;
- non parte da solo: va avviato prima di `docker compose up`.

### Dove Docker aiuta

- **Stesso ambiente ovunque:** sul tuo PC, sul PC dell'evento, su un server. Niente "sul mio funziona".
- **Installazione per l'admin:** installi Docker Desktop, doppio clic su `start.bat`. Niente Python, Node, venv.
- **Deploy identico:** l'immagine che provi in locale è quella che metti online.
- Porta con sé la versione di Python (3.12.10) e Node: non devi gestirle per l'esecuzione.

### Dove Docker rallenta lo sviluppo

- Con il codice su un disco Windows montato dentro un container Linux, i file cambiano più lentamente e l'hot-reload (Vite) può diventare lento o instabile.
- Ogni modifica alle dipendenze richiede una ricostruzione dell'immagine.
- Debug e messaggi d'errore sono un livello più indiretti: peggio per chi si fa aiutare da un'AI e deve copiare log.

### Strategia consigliata (D-14): "sviluppo nativo, esecuzione in Docker"

| Momento | Come | Perché |
|---|---|---|
| **Sviluppo (Fasi 1–6)** | Nativo: `venv` + `uvicorn --reload` e `npm run dev` | ciclo modifica→vedi risultato immediato |
| **Fine Fase 1** | **Smoke test Docker**: costruisci l'immagine con la sola pagina "hello" + login | scopri subito problemi di Docker su *tuo* Windows, quando il progetto è minuscolo |
| **Ad ogni fase (10 minuti)** | `docker compose up --build` e prova la funzione nuova | l'immagine non "marcisce" |
| **Uso reale / evento** | Solo Docker: `start.bat` | ambiente pulito e ripetibile |
| **Deploy online** | Stessa immagine | |

Se vuoi *comunque* sviluppare dentro Docker, tieni il repository **dentro il filesystem di WSL 2** (es. `\\wsl$\Ubuntu\home\tuo\confetture-manager`), non su `C:\`: è la condizione per avere prestazioni decenti. Sconsigliato come prima esperienza.

### ⚠️ L'avvertimento su SQLite in Docker (importante)

Il database SQLite **non va messo in una cartella di Windows montata nel container** (bind mount). Su Docker Desktop quei mount passano da un file system di rete virtuale, dove i file di lock/memoria condivisa di SQLite (modalità WAL) possono dare errori o corrompersi.

**Regola:** il database vive in un **volume Docker con nome** (`confetture_data`), che sta nel disco Linux interno di Docker. Per avere copie leggibili su Windows si usa il comando di backup, che scrive un file *chiuso* in una cartella montata (`./backups`). Questo è già impostato nei file in `templates/`.

### File pronti in `templates/`

`Dockerfile` (build a due stadi: compila il frontend, poi immagine Python finale) · `docker-compose.yml` (un servizio, volume con nome, porta solo su `127.0.0.1`) · `.dockerignore` · `.env.example` · `.gitignore` · `.gitattributes` · `start.bat` · `stop.bat` · `backup.bat` · `dev.bat`.

> ⚠️ Questi file **non sono stati eseguiti** in questo ambiente (non c'è Docker qui). Sono scritti con cura, ma la prima volta che li usi (fine Fase 1) potrebbero servire piccoli aggiustamenti: incolla l'eventuale errore all'AI. È esattamente il motivo dello smoke test precoce.

## 5. Modalità dell'app: `APP_MODE`

Un solo codice, due modalità, scelta da variabile d'ambiente:

| `APP_MODE` | Cosa registra | Dove gira |
|---|---|---|
| `admin` (default) | tutte le rotte: `/api/*` amministrative + `/api/public/*` + interfaccia admin | il tuo PC (Docker) |
| `public` (post-MVP) | **solo** `/api/public/*`, pagine pubbliche, e `POST /api/ingest` protetto da `PUBLISH_TOKEN` | un server Internet |

Flusso "Pubblica sul sito": l'admin locale, dopo aver creato lo snapshot, lo invia via HTTPS a `POST /api/ingest` del sito pubblico. Il sito pubblico non contiene alcun dato amministrativo e, in modalità `public`, le rotte admin **non esistono nemmeno**. Questo rispetta la tua "architettura preferita" senza due codebase.

## 6. Dove pubblicare (post-MVP, senza fretta)

Per un solo container con un volume, qualsiasi opzione va bene. Ordinate per semplicità:

1. **PaaS con volume persistente** (Fly.io, Railway, Render con disco): pochi comandi, HTTPS incluso. Verifica prezzi e condizioni al momento della scelta.
2. **Un piccolo VPS** con Docker + Caddy (HTTPS automatico): più controllo, più manutenzione.

In entrambi i casi: `APP_MODE=public`, `SECRET_KEY` e `PUBLISH_TOKEN` come segreti dell'host, volume per il database, HTTPS obbligatorio. Un server nell'Unione Europea semplifica gli aspetti sulla privacy dei nomi pubblicati.
Il **deploy dell'MVP è locale**: `start.bat` sul PC dell'admin.

## 7. Sicurezza pratica (checklist rapida)

- `.env` mai su Git (già in `.gitignore`). Cambia `SECRET_KEY` (stringa lunga casuale).
- Porta pubblicata solo su `127.0.0.1:8000` finché è un uso locale.
- Repository **privato** su GitHub prima del primo dato reale.
- Nessun CSV o database reale nel repository (`data/`, `backups/`, `*.db`, `*.csv` in `.gitignore`, tranne `fixtures/`).
- Backup: `backup.bat` prima di ogni sessione importante + export JSON a fine lavoro.
