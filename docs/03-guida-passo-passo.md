# Guida passo-passo: dall'ambiente al deploy

Pensata per chi **non si sente sicuro di fare "il resto"** e si fa aiutare da un'AI. Ogni fase ha: **obiettivo → cosa chiedere all'AI → come verificare → trappole**. Non passare alla fase successiva finché i punti "Fatto quando" non sono veri.

---

## Come lavorare con l'AI (leggi prima)

**Regole che evitano il 90% dei problemi**

1. **Un pezzo alla volta.** Mai "costruisci tutta l'app". Ogni richiesta = una fetta verticale piccola (es. "lista Confetture: modello, endpoint, pagina").
2. **Dai sempre il contesto:** `AGENTS.md` + le sezioni del PRD citate per ID (es. `IMP-7`, `A4`). L'AI lavora bene con riferimenti precisi.
3. **Chiedi prima il piano, poi il codice.** "Prima elenca i file che creerai/modificherai e i test. Aspetta il mio ok."
4. **Un commit Git per ogni fetta funzionante.** Se l'AI rovina qualcosa, torni indietro con `git restore .` o `git reset --hard`.
5. **Fai eseguire i test e incolla l'output** (anche gli errori: sono utili, non vergognarti).
6. **Non far cambiare le regole dell'algoritmo all'AI.** Se un test fallisce, si corregge il codice, non la specifica `01`. Se pensi che la specifica sia sbagliata, cambiala tu e poi fai aggiornare test e codice.
7. **Controlla una cosa alla volta nel browser.** Dopo ogni fetta: 2 minuti di prova manuale.
8. **Sessioni brevi e focalizzate.** Se la conversazione si allunga e l'AI "si dimentica", apri una nuova sessione e ridai `AGENTS.md` + la fase.

**Modello di richiesta (copia e adatta)**

```
Contesto: leggi AGENTS.md e docs/PRD_v2.md (sezioni: <ID o titoli>).
Obiettivo: <una frase>.
Vincoli: rispetta lo stack di AGENTS.md; nessuna nuova dipendenza senza chiedermelo.
Prima di scrivere codice: elenca i file che creerai/modificherai e i test che aggiungerai.
Dopo il mio ok: implementa, esegui i test, mostrami come verificare a mano.
```

**Cosa chiedere all'AI quando qualcosa si rompe**

```
Ecco il comando che ho eseguito e l'errore completo: <incolla>.
Spiega la causa in italiano semplice prima di proporre la correzione. Poi correggi cambiando il minimo indispensabile.
```

---

## Fase 0 — Preparare Windows

**Obiettivo:** avere gli strumenti giusti, una volta sola.

**Installa (in quest'ordine)**

1. **Git for Windows** (impostazione consigliata: *Checkout as-is, commit Unix-style line endings*).
2. **Python 3.12.10** dal sito python.org (spunta *Add python.exe to PATH*). Verifica: `py -3.12 --version` deve dire `3.12.10`.
3. **Node.js 22 LTS**. Verifica: `node -v` (deve essere 22.12 o superiore).
4. **VS Code** (o l'editor/assistente AI che usi).
5. **Docker Desktop** con WSL 2 (installalo ora, lo userai da fine Fase 1). Se chiede di abilitare WSL 2/virtualizzazione, segui le istruzioni; se la virtualizzazione è spenta va accesa nel BIOS/UEFI.
6. Un account **GitHub** e un **repository privato** vuoto `confetture-manager`.

**Trappole**
- Metti il progetto in una cartella semplice come `C:\dev\confetture-manager`. **Non** dentro OneDrive/Desktop/Documenti sincronizzati: la sincronizzazione può bloccare o corrompere file SQLite e `node_modules`.
- In PowerShell l'attivazione del venv può dare errore di "esecuzione script disabilitata". Soluzione una tantum: `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`. Oppure usa il **Prompt dei comandi** (cmd).

**Fatto quando:** `git --version`, `py -3.12 --version`, `node -v`, `docker --version` rispondono senza errori.

---

## Fase 1 — Scheletro del progetto (+ smoke test Docker)

**Obiettivo:** app minima che parte: login funzionante, pagina React con un componente shadcn, tutto anche in Docker.

**1.1 Repository e cartelle**
```
cd C:\dev
git clone <URL-del-tuo-repo-privato> confetture-manager
cd confetture-manager
```
Copia nel repo: `docs/` (questi file), `AGENTS.md`, `apps-script/`, `fixtures/`, e i file di `templates/` nella radice (`Dockerfile`, `docker-compose.yml`, `.dockerignore`, `.env.example`, `.gitignore`, `.gitattributes`, `*.bat`). Copia `.env.example` in `.env` e cambia `SECRET_KEY`.

**1.2 Backend**
```
mkdir backend
cd backend
py -3.12 -m venv venv
venv\Scripts\activate
```

*Chiedi all'AI:* "Crea lo scheletro FastAPI in `backend/app` come in `docs/02` §3: `main.py`, `config.py` (pydantic-settings da `.env`), `db.py` (SQLAlchemy, SQLite con foreign_keys ON e WAL), `GET /api/health`, `requirements.txt` e `requirements-dev.txt` con versioni fissate, e `cli.py` con i comandi `create-admin`, `migrate`, `backup`."

Lo scheletro FastAPI è in `backend/app` (configurazione da `.env`, SQLite con foreign keys e WAL, health endpoint, CLI e dipendenze fissate). Dalla cartella `backend/`, installa le dipendenze e avvia il server:
```
venv\Scripts\activate
pip install -r requirements-dev.txt
uvicorn app.main:app --reload
```
Apri `http://127.0.0.1:8000/api/health` e `http://127.0.0.1:8000/docs` (Swagger).

**1.3 Autenticazione admin** (PRD §5, SEC-1, A18)

*Chiedi:* "Implementa `users`, Alembic con la prima migrazione, `python -m app.cli create-admin` (chiede la password), `POST /api/auth/login|logout`, `GET /api/auth/me`, cookie di sessione firmato, registro accessi. Test pytest: senza login → 401."
Crea l'utente: `python -m app.cli create-admin`.

Implementati: modelli `users` e `admin_access_logs`, migrazione iniziale Alembic, sessione firmata e API login/logout/me. Le API private richiedono login; `/api/health`, `/api/auth/login` e `/api/public/*` sono escluse. Prima di creare il singolo account admin, dalla cartella `backend/` esegui:
```
python -m app.cli migrate
python -m app.cli create-admin
```
Il comando chiede username e password (due volte; minimo 12 caratteri) senza mostrare la password digitata. In alternativa, `create-admin` applica automaticamente le migrazioni mancanti. Le migrazioni su un database esistente creano prima un backup SQLite coerente.

**1.4 Frontend con shadcn/ui**
In un secondo terminale, dalla radice:
```
npm create vite@latest frontend -- --template react-ts
cd frontend
npm install
npm install tailwindcss @tailwindcss/vite
npm install -D @types/node
```
Poi (o chiedi all'AI di farlo, ma è bene che tu veda i passaggi):
1. `src/index.css` → sostituisci tutto con `@import "tailwindcss";`
2. In `tsconfig.json` **e** `tsconfig.app.json` aggiungi `"baseUrl": "."` e `"paths": { "@/*": ["./src/*"] }`.
3. In `vite.config.ts`: plugin `tailwindcss()`, alias `@` → `./src`, e `server.proxy` `'/api' → 'http://127.0.0.1:8000'`.
4. `npx shadcn@latest init` (scegli lo stile e il colore base che ti piacciono: si cambiano dopo).
5. `npx shadcn@latest add button card input label sonner`
6. `npm run dev` → apri `http://localhost:5173`.

Implementati: login shadcn collegato alla sessione, rotta protetta `/`, Home iniziale con "Nuova Confettura" disabilitato, TanStack Query, React Router e script `npm run gen:api` (con il backend attivo).

**1.5 Smoke test Docker (10 minuti, non saltare)**
```
docker compose up --build
```
Apri `http://localhost:8000`: devi vedere la pagina di login servita dal container. Poi `docker compose exec app python -m app.cli create-admin` e prova il login.

**Fatto quando:**
- login funziona in sviluppo *e* in Docker;
- `pytest` passa;
- il repository ha il primo commit su GitHub (senza `.env`, senza `node_modules`, senza `venv`).

**Trappole:** se `docker compose up` fallisce, incolla l'errore all'AI (è normale al primo colpo). Il tag `python:3.12.10-slim` dovrebbe esistere; se Docker lo rifiuta usa `python:3.12-slim`.

---

## Fase 2 — Dominio e database

**Obiettivo:** tutte le tabelle di PRD §18 e la gestione delle Confetture.

*Stato (in 3 richieste separate):*
1. Implementati i modelli SQLAlchemy e la migrazione Alembic per tutte le tabelle di PRD §18, con vincoli, cascate e l'indice univoco parziale su `is_public_current`. I test verificano A19 e i vincoli di unicità.
2. Implementati gli endpoint CRUD `/api/confetture` (nome univoco, data, URL form) e i relativi test API.
3. Implementata la Home: elenco, creazione, modifica, cancellazione con `AlertDialog` di conferma e distinzione "pubblica corrente" / "in preparazione".

**shadcn da aggiungere:** `table`, `dialog`, `alert-dialog`, `dropdown-menu`, `badge`, `form`, `select`, `checkbox`, `switch`.

**Fatto quando:** crei/modifichi/cancelli una Confettura dall'interfaccia; cancellandola non restano righe orfane (A19); la migrazione crea un backup del database prima di modificarlo.

---

## Fase 3 — Importazione (struttura + CSV)

**Obiettivo:** dall'esportazione del Form a una Confettura popolata, senza inserire a mano gli strumenti mancanti.

**3.1 Esporta la struttura dal Google Form (tu, una volta per Confettura)**
1. Apri il Form → menu ⋮ → **Editor di script** (Apps Script).
2. Incolla il contenuto di `apps-script/export-form-structure.gs`, salva.
3. Esegui la funzione `exportFormStructure` (la prima volta Google chiede i permessi: è il *tuo* script sul *tuo* form).
4. Nel registro compare il link a un file `form-structure-….json` nel tuo Drive: scaricalo.

**3.2 Sviluppo (in 6 richieste separate)**
1. **Completato:** upload e validazione del JSON di struttura (formato in `fixtures/form-structure.realistic.json`), selezione delle domande-brano, creazione di brani e slot (IMP-1…IMP-3) e creazione manuale alternativa (IMP-6). Le note inserite manualmente sono amministrative. La revisione delle famiglie resta nel passo 2.
2. **Completato:** tabella Famiglie con proposta automatica per parole chiave, incluso `is_required = false` da "opzional"; l'admin conferma o corregge famiglia, vocalità e obbligatorietà senza modificare il nome originale dello slot (IMP-7, IMP-8).
3. **Modulo puro e test completati:** parser CSV con `fixtures/responses.realistic.csv` e `responses.broken-truncated.csv`; coperti virgolette, virgole, righe multilinea, celle vuote, Unicode/BOM, colonne incoerenti, riga troncata, trim IMP-18, proposta (non applicata automaticamente) di riparazione delle intestazioni/testi corrotti IMP-12, match delle opzioni specifiche del brano con priorità all'opzione più lunga, testo residuo come commento e casi A2, A3, A22. Nella schermata di import struttura è disponibile "Seleziona tutto" per le domande checkbox importabili.
4. **Completato:** wizard di mapping a ruoli (nome / e-mail / strumenti dichiarati / commento generale / brano / ignora), anteprima, correzione solo su conferma delle intestazioni/testi, validazione con errori bloccanti riga/colonna e approvazione esplicita. Conserva CSV originale e hash SHA-256; una seconda importazione è rifiutata.
5. **Completato:** modifica di intestazioni e celle sul CSV di lavoro (il file originale e il suo hash restano invariati). "Ripristina importazione" rimuove il CSV, il mapping e le correzioni, oltre ai musicisti creati da quel CSV e ai relativi dati derivati; conserva struttura e dati inseriti manualmente e consente di caricare un CSV sostitutivo.
6. "Verifica manuale con il **tuo** CSV reale (non solo le fixture): importalo e controlla a occhio che i brani e le candidature siano quelli attesi prima di procedere con le fasi successive."

**Fatto quando:** con i file d'esempio ottieni una Confettura con brani, slot (anche quelli senza voti), musicisti e candidature; le intestazioni corrotte vengono riconosciute e riparate solo dopo conferma; la colonna commenti generali non genera un brano fittizio; un CSV con uno strumento sconosciuto viene respinto per intero con messaggio chiaro; un secondo CSV viene rifiutato finché non usi "Ripristina importazione"; la sostituzione conserva i dati manuali e rimuove quelli derivati dal primo CSV; hai provato anche il tuo CSV reale (non solo le fixture).

**Trappole**
- Le intestazioni del CSV sono i **testi** delle domande: il collegamento è fatto nel wizard, non "magicamente", e può richiedere di riparare prima un'intestazione corrotta.
- Non dare per scontato l'ordine delle colonne: nel Form reale gli "strumenti dichiarati" vengono **prima** del nome.
- Non costruire un catalogo globale di strumenti: ogni brano ha le sue opzioni testuali, anche se il "senso" è lo stesso (`Chitarra 2` vs `Chitarra 2 (Solo)`).
- Quando trovi un'anomalia nuova nel tuo CSV reale, crea subito un test con dati finti che la riproduce (mai con dati reali nei test).

---

## Fase 4 — Algoritmo (prima i test)

**Obiettivo:** implementare fedelmente `01-algoritmo.md`.

*Chiedi (in ordine):*
1. "Scrivi **solo i test** `backend/tests/test_algorithm.py` per i casi T1–T14 di `docs/01-algoritmo.md` §8, usando dataclass di input semplici. I test devono fallire perché il codice non esiste. Fammi vedere la lista."
2. **Completato:** implementato `services/algorithm/` come modulo puro, con fasi 0–4 e chiavi K1–K6; i test golden sono verdi.
3. **Completato:** `POST /api/confetture/{id}/algorithm/run` carica lo stato dal DB, salva l'Undo, esegue il modulo puro, sostituisce le assegnazioni non bloccate dei brani attivi e restituisce assegnazioni, decisioni, criticità e conteggio delle modifiche.
4. **Completato:** `POST /api/confetture/{id}/algorithm/resolve-ties` (D-03) risolve opt-in i pareggi per nome completo e si può annullare; `POST /api/confetture/{id}/undo` (A16) ripristina assegnazioni e blocchi dallo snapshot più recente.

Undo resta responsabilità del servizio applicativo (passo 3); il modulo puro non salva né ripristina stato.

**Fatto quando:** T1–T14 passano; due esecuzioni consecutive danno lo stesso risultato (T13); su un CSV di prova vedi un numero ragionevole di "slot da decidere" e i musicisti critici sono spiegati.

**Trappole:** l'AI può "semplificare" introducendo `random`, `sorted()` per nome/ID o `set` non ordinati. Il test di determinismo (T13) serve a scoprirlo. Se i risultati su dati reali ti sembrano sbagliati, non modificare il codice a caso: descrivi la situazione, decidi tu la regola giusta, aggiorna `01` e i test, poi il codice.

---

## Fase 5 — Workspace: scaletta, drag-and-drop, analytics

**Obiettivo:** la schermata principale del PRD §13.

*Chiedi (una fetta per volta):*
1. **Completato:** `GET /api/confetture/{id}/workspace` restituisce stato dei brani e slot, assegnazioni/candidature, carichi e rapporti, medie e distribuzioni per famiglia, criticità, slot da decidere e proposte extra ricalcolate; test numerici per gli indicatori (PRD §14, `01` §6–§7).
2. **Completato:** pagina Workspace con intestazione e azioni disponibili, analytics, elenco musicisti richiudibile chiuso di default, scaletta espandibile e colori/icone del PRD §13.3. Pubblicazione, PDF ed export JSON restano disabilitati fino alle rispettive API.
3. **Completato:** filtri di §13.4 per stato dei brani, carico dei musicisti, famiglia e musicista.
4. **Implementato:** assegnazione con **click** sui chip candidato, blocco/sblocco, nascondi/mostra, note e tonalità, obbligatorio/facoltativo e aggiunta slot (DOM-10). Test backend, build e lint passano; resta lo smoke test manuale dei flussi con sessione autenticata.
5. **Implementato:** drag-and-drop con `@dnd-kit` per candidato→slot, sostituzione, spostamento/scambio tra assegnazioni e riordino brani (UI-1…UI-4); validazione lato server, annullamento con toast per operazioni non valide e Undo del riordino. Il pulsante nascondi/mostra resta allineato a destra dell’intestazione espandibile della card brano. Build/lint frontend e test API passano; resta lo smoke test manuale autenticato.
6. **Implementato:** pannello laterale candidati con shadcn `Sheet`, proposte extra raggruppate e ordinate, ricerca di musicisti anche fuori lista, assegnazione manuale con candidatura admin e nota privata collegata allo slot (EXT-1…EXT-6). L’assegnazione extra e la candidatura sono atomiche e Undo ripristina entrambe; verificati con test API.
7. **Implementato:** Undo dal frontend e azione «Annulla» nel toast dopo il rilancio dell'algoritmo (UI-6, UI-7); comando per bloccare in un'unica operazione le assegnazioni dei soli brani completi e visibili (UI-5). Lo snapshot permette di annullare il blocco massivo. L'altezza dell'accordion segue il contenuto aggiornato quando si aggiungono slot; verificare lo smoke test manuale autenticato.

**shadcn da aggiungere:** `accordion`, `collapsible`, `sheet`, `tabs`, `tooltip`, `scroll-area`, `separator`, `progress`, `skeleton`, `alert`, `popover`, `command` (solo se serve), `toggle-group`.

**Fatto quando:** A6–A11, A13, A16 sono verificabili a mano nell'interfaccia; una scaletta di ~100 brani scorre senza scatti.

**Trappole:** il drag-and-drop è la parte più delicata: procedi per gradini (prima riordino brani, poi candidato→slot, poi scambio). Con `@dnd-kit` usa un `DragOverlay` e un **drag handle** per non interferire con il click.

---

## Fase 6 — Snapshot, PDF, backup JSON

*Chiedi:*
1. **Implementato:** `POST /api/confetture/{id}/publish` crea uno snapshot immutabile provvisorio o ufficiale con i soli brani visibili e stati per-slot `locked/tentative/open` (PUB-2…PUB-4, A14). `GET /api/confetture/{id}/snapshots` restituisce lo storico; Workspace permette di pubblicare e consultarlo. Il termine `confirmed` è sostituito da `locked` come precisato in PUB-3 e D-07. Test API coprono privacy, stati, ordinamento e immutabilità.
2. **Implementato:** PDF ReportLab A4 verticale generato solo dall'ultimo snapshot, con pagine numerate, dicitura provvisoria/ufficiale, ora UTC, stati distinguibili in bianco e nero (`tentative` in corsivo con asterisco; slot aperti “Da assegnare”), nome completo salvo necessità di abbreviazione o alias `short_name`, filtro personale per musicista e nome file conforme a PDF-6. Il PDF personale include solo assegnazioni `locked/tentative` e mantiene la posizione generale del brano. Test verificano generazione, almeno una pagina, formato A4, nomi file, filtro e autenticazione.
3. **Implementato:** Home esporta e ripristina backup JSON autenticati (BKP-1…BKP-4, A17), inclusi struttura, musicisti, candidature, commenti, preferenze, assegnazioni, snapshot e CSV originale/di lavoro; l’import valida schema e riferimenti, assegna nuovi ID e li rimappa. Una collisione di nome non sovrascrive dati: l’amministratore può riprovare con un nome alternativo. Test verificano ripristino su archivio senza Confetture, collisione, autenticazione e dati collegati.
4. **Implementato:** il selettore del PDF personale elenca tutti i musicisti della Confettura. Per chi non ha assegnazioni nello snapshot genera comunque un PDF personale valido, esplicitamente vuoto.

**Fatto quando:** stampi il PDF e lo trovi utilizzabile in bianco e nero; A14, A15, A17 sono veri; il roundtrip JSON conserva tutto.

**Trappole:** ReportLab e caratteri accentati/Unicode: usa un font TrueType incluso nel progetto (es. DejaVu Sans) invece del font predefinito, così accenti e simboli non si rompono.

---

## Fase 7 — Rifinitura e Docker di produzione

- Registro accessi visibile nella Home (SEC-3).
- Messaggi di errore chiari in italiano; stati di caricamento (`Skeleton`).
- Comando `backup` (SQLite online backup) e backup automatico prima delle migrazioni (BKP-5). `backup.bat` lo esegue nel container.
- Verifica **offline**: stacca Internet e usa l'app (NFR-3). Nessuna richiesta a CDN/font esterni (controlla la scheda Rete del browser).
- README d'uso per l'admin: 1 pagina, con `start.bat`, `stop.bat`, `backup.bat`.
- **Prova a freddo:** su un altro PC (o dopo `docker compose down -v` e nuova clonazione) segui il README da zero. Se non ti riesce da solo, il README va migliorato.
- Ripassa i criteri A1–A19.

**Fatto quando:** un'altra persona, con solo il README, riesce ad avviare l'app, importare i file d'esempio e scaricare un PDF.

---

## Fase 8 — Deploy

**8.1 Deploy locale (l'MVP finisce qui)**
- PC dell'admin con Docker Desktop. `start.bat` → `http://localhost:8000`.
- Prima dell'uso reale: repository privato, `.env` con `SECRET_KEY` vera, un `backup.bat` di prova e un ripristino di prova da JSON.
- Aggiornare l'app: `git pull` poi `start.bat` (ricostruisce l'immagine; le migrazioni girano all'avvio con backup automatico).

**8.2 Sito pubblico (opzionale, dopo l'MVP — Fase 9)**
1. Implementa `APP_MODE=public` (`02` §5): rotte pubbliche, pagine read-only, `POST /api/ingest` con `PUBLISH_TOKEN`.
2. Scegli l'host (`02` §6). Crea l'app con la stessa immagine, volume persistente, segreti come variabili dell'host, HTTPS.
3. Nel Workspace, il pulsante "Pubblica sul sito" invia lo snapshot.
4. Verifica che senza login non si veda nulla di privato (A18, PRD §16).

---

## Riepilogo: stima dello sforzo e ordine di priorità

| Fase | Contenuto | Difficoltà per te (con AI) |
|---|---|---|
| 0 | Ambiente | facile, mezza giornata |
| 1 | Scheletro + shadcn + Docker smoke | media (la prima volta) |
| 2 | Dominio e DB | facile |
| 3 | Import | media-alta (parser e wizard) |
| 4 | Algoritmo | media (grazie a `01` e ai test) |
| 5 | Workspace e DnD | **alta** (la parte più lunga) |
| 6 | Snapshot/PDF/JSON | media |
| 7 | Rifinitura | facile-media |
| 8 | Deploy | facile (locale) |

**Se il tempo stringe**, taglia in quest'ordine: filtri secondari → analytics avanzate → drag-and-drop dei candidati (restano click + riordino) → funzione "Risolvi pareggi". **Non tagliare mai**: import corretto, algoritmo con test, blocchi, snapshot, PDF, backup JSON.
