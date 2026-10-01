# Confetture Manager

Applicazione per organizzare le assegnazioni musicali dell'evento **Confetture**: importa le candidature raccolte da un Google Form, propone un'assegnazione equa con un algoritmo deterministico, lascia all'amministratore l'ultima parola su ogni dettaglio, e pubblica la scaletta — con i relativi PDF — su un sito pubblico separato.

Repository **privato**: contiene (o conterrà, nel database locale) dati personali dei musicisti. Gira **interamente in locale**, in Docker, sul PC dell'amministratore: non è mai raggiungibile da Internet, e non deve esserlo.

---

## Indice

- [Cosa fa l'applicazione](#cosa-fa-lapplicazione)
- [Requisiti](#requisiti)
- [Primo avvio (setup completo)](#primo-avvio-setup-completo)
- [Uso quotidiano](#uso-quotidiano)
- [Backup](#backup)
- [Aggiornare l'applicazione](#aggiornare-lapplicazione)
- [Collegamento con il sito pubblico](#collegamento-con-il-sito-pubblico)
- [Struttura del repository](#struttura-del-repository)
- [Documentazione di progetto](#documentazione-di-progetto)
- [Risoluzione dei problemi](#risoluzione-dei-problemi)
- [Sicurezza e privacy](#sicurezza-e-privacy)
- [Sviluppo (facoltativo)](#sviluppo-facoltativo)

---

## Cosa fa l'applicazione

**Importazione.** Uno script Apps Script esporta la struttura del Google Form (brani e strumenti disponibili, inclusi quelli senza voti) in un file JSON; l'amministratore lo carica, conferma famiglia strumentale e obbligatorietà di ogni slot, poi importa il CSV delle risposte tramite un wizard di mapping che assegna un ruolo a ogni colonna (nome, e-mail, strumenti dichiarati, commento generale, brano). Il wizard riconosce selezioni multiple nella stessa cella, propone la riparazione di intestazioni corrotte da problemi di codifica, e blocca l'intera importazione — con l'indicazione precisa di riga e colonna — davanti a qualunque dato ambiguo.

**Assegnazione.** Un algoritmo deterministico (nessuna casualità, nessuna scelta nascosta) propone un'assegnazione completa in pochi millisecondi, rispettando sempre le assegnazioni che l'amministratore ha bloccato in precedenza. Dove non può decidere in modo univoco — un pareggio reale, un doppio ruolo conteso — segnala il caso invece di scegliere a caso, e un pulsante opzionale permette di risolvere i pareggi residui in un colpo solo, restando comunque annullabile.

**Correzione umana.** Nel workspace, l'amministratore vede a colpo d'occhio brani completi, quasi completi e incompleti, slot da decidere, musicisti senza assegnazioni o con carico squilibrato. Può correggere con trascinamento o click, bloccare singole assegnazioni, nascondere un brano, annotare proposte per gli strumenti scoperti, e annullare l'ultima operazione (inclusa un'intera esecuzione dell'algoritmo).

**Pubblicazione.** Quando la scaletta è pronta, un click crea uno **snapshot** immutabile (provvisorio o ufficiale) e genera i PDF — generale e uno per ciascun musicista. Un secondo click, separato e esplicito, invia quello snapshot al sito pubblico (vedi [sotto](#collegamento-con-il-sito-pubblico)).

**Conservazione.** Ogni Confettura può essere esportata in un unico file JSON e reimportata altrove; un comando da terminale crea in qualunque momento un backup coerente del database.

Specifica completa del prodotto e dell'algoritmo in [`docs/`](#documentazione-di-progetto).

## Requisiti

- **Windows 10/11**, con **Docker Desktop** installato e avviato (richiede WSL 2; Docker Desktop lo configura in automatico se mancante).
- Nessun altro software per l'uso quotidiano: **non servono Python, Node.js o altro**. Servono solo per modificare il codice (vedi l'ultima sezione).

Verifica che Docker Desktop sia attivo: l'icona nella barra delle applicazioni deve indicare "Running"/"Engine running".

## Primo avvio (setup completo)

Questi passaggi si fanno **una sola volta**.

### 1. Clona il repository

```
git clone <url-del-tuo-repo-privato> confetture-manager
cd confetture-manager
```

### 2. Crea il file di configurazione

Copia `.env.example` in un nuovo file chiamato `.env`, nella stessa cartella:

```
copy .env.example .env
```

Apri `.env` e genera una chiave segreta per `SECRET_KEY` (una stringa lunga e casuale, usata per proteggere le sessioni di accesso):

```
py -3.12 -c "import secrets; print(secrets.token_urlsafe(48))"
```

Incolla il risultato come valore di `SECRET_KEY`.

> ⚠️ Il file `.env` contiene segreti: non va **mai** condiviso né caricato su Git (è già escluso in `.gitignore`).

Le variabili `GH_PAGES_REPO` e `GH_PAGES_TOKEN` servono solo per la pubblicazione sul sito pubblico e possono restare vuote finché non arrivi a quel punto — vedi [Collegamento con il sito pubblico](#collegamento-con-il-sito-pubblico).

### 3. Avvia l'applicazione

Doppio clic su **`start.bat`**. Lo script verifica Docker Desktop e il file `.env`, costruisce l'immagine (la prima volta richiede qualche minuto), avvia il container e apre il browser su `http://localhost:8000`. Le esecuzioni successive sono molto più rapide.

### 4. Crea l'utente amministratore

Al primo avvio il database è vuoto:

```
docker compose exec app python -m app.cli create-admin
```

Ti verrà chiesto un nome utente e una password. Da questo momento puoi accedere dalla schermata di login.

**Setup completato.** Da ora in poi basta `start.bat`.

## Uso quotidiano

| Azione | Comando |
|---|---|
| Avviare l'applicazione | doppio clic su **`start.bat`** |
| Aprire l'applicazione (se già avviata) | `http://localhost:8000` nel browser |
| Fermare l'applicazione | doppio clic su **`stop.bat`** |
| Fare un backup del database | doppio clic su **`backup.bat`** |

Fermare l'applicazione (`stop.bat`) **non cancella alcun dato**: il database resta nel suo volume Docker dedicato e lo ritrovi intatto al prossimo avvio.

## Backup

Esegui **`backup.bat`** prima di ogni sessione di lavoro importante (un import massiccio, un rilancio dell'algoritmo su una Confettura quasi definitiva). Crea una copia coerente del database in `backups/`, leggibile anche fuori da Docker.

In aggiunta, da ogni Confettura puoi esportare un **backup JSON completo** dall'interfaccia ("Esporta JSON"): è il modo consigliato per avere un punto di ripristino portabile prima di modifiche importanti, e per trasferire una Confettura su un'altra installazione.

## Aggiornare l'applicazione

```
git pull
```

poi di nuovo `start.bat`: ricostruisce l'immagine con le modifiche e applica le eventuali migrazioni del database, creando prima un backup di sicurezza.

## Collegamento con il sito pubblico

Confetture Manager gira **solo in locale**: non è raggiungibile da Internet e non deve esserlo. La parte visibile al pubblico — l'ultima scaletta pubblicata, con i PDF scaricabili — vive in un **secondo repository, separato e pubblico**, `confetture-pubblico`, ospitato su **GitHub Pages**.

**Non esiste alcuna connessione "live" tra le due applicazioni.** Il PC su cui gira questa app è dietro NAT, come ogni PC domestico: nessuno da Internet può raggiungerlo, ed è bene che sia così. Il collegamento funziona quindi nella direzione opposta, e solo in un istante preciso:

```
Confetture Manager (qui, locale)  ──[al click "Pubblica sul sito"]──►  confetture-pubblico  ──►  sito live
   genera snapshot + PDF              via GitHub Contents API                (GitHub Pages)
                                       (HTTPS, token scoped al solo repo)
```

In pratica:

1. Premi **"Pubblica"**: viene creato uno **snapshot** interno, immutabile (provvisorio o ufficiale).
2. Premi **"Pubblica sul sito"**: l'applicazione genera i PDF (generale e per ciascun musicista) e invia i file aggiornati — `data/latest.json` e i PDF — al repository `confetture-pubblico`, tramite le **GitHub Contents API**, usando il token configurato in `.env` (`GH_PAGES_REPO`, `GH_PAGES_TOKEN`).
3. GitHub Pages ricostruisce il sito pubblico in pochi secondi (fino a circa un minuto), rendendo visibile a chiunque abbia il link la nuova scaletta e i relativi PDF.

**Punti importanti:**

- L'aggiornamento avviene **solo** quando premi "Pubblica sul sito": il tuo PC può restare spento in ogni altro momento, senza che il sito pubblico ne risenta — mostra semplicemente l'ultimo contenuto ricevuto.
- Il repository pubblico contiene **esclusivamente** ciò che è già pensato per essere pubblico (nomi dei musicisti, scaletta, PDF): nessun dato privato (e-mail, affidabilità, note interne, candidature) lascia mai questa applicazione.
- Il token di pubblicazione è **limitato al solo repository pubblico** (permesso "Contents: Read and write", nient'altro) e resta sempre nel tuo `.env` locale, mai nel repo pubblico.
- Se il sito pubblico risultasse mai disallineato, la correzione è sempre la stessa: tornare qui e premere di nuovo "Pubblica sul sito". Non si modifica mai `confetture-pubblico` a mano.

La configurazione iniziale del repository pubblico (creazione, attivazione di GitHub Pages, generazione del token) è descritta in `docs/04-pubblicazione-github-pages.md` e, in modo speculare, nel README di `confetture-pubblico` stesso.

## Struttura del repository

```
confetture-manager/
├─ docs/                   ← specifica di prodotto, architettura, algoritmo, pubblicazione
├─ backend/                ← applicazione FastAPI (API, logica di dominio, database)
├─ frontend/               ← interfaccia React (compilata dentro l'immagine Docker)
├─ apps-script/            ← script per esportare la struttura dal Google Form
├─ Dockerfile, docker-compose.yml
├─ .env                    ← la tua configurazione locale (non versionata)
├─ backups/                ← backup del database (non versionati)
└─ start.bat, stop.bat, backup.bat, dev.bat
```

## Documentazione di progetto

| File | Contenuto |
|---|---|
| `docs/PRD_v2.md` | Specifica di prodotto completa: requisiti, modello dati, regole, criteri di accettazione |
| `docs/01-algoritmo.md` | Specifica normativa dell'algoritmo di assegnazione, con casi di prova |
| `docs/02-architettura-stack-docker.md` | Stack tecnico, architettura, scelte su Docker |
| `docs/04-pubblicazione-github-pages.md` | Dettagli tecnici del collegamento con il sito pubblico |
| `docs/00-valutazione-prd-v1.md` | Storico delle decisioni di progetto |

## Risoluzione dei problemi

**"Docker Desktop non è in esecuzione"** — Avvialo dal menu Start, attendi lo stato "Running", riprova `start.bat`.

**La porta 8000 risulta già occupata** — Chiudi l'altra applicazione, oppure modifica la porta pubblicata in `docker-compose.yml` (es. `127.0.0.1:8001:8000`) e apri `http://localhost:8001`.

**Il browser mostra una pagina vuota o un errore dopo un aggiornamento** — Ricarica ignorando la cache (`Ctrl+F5`).

**Ho dimenticato la password dell'amministratore** — Nessun recupero automatico (un solo amministratore, per scelta di progetto). Crea un nuovo utente con `docker compose exec app python -m app.cli create-admin`.

**Qualcosa si è rotto dopo un aggiornamento** — Esegui `docker compose up --build` da terminale, nella cartella del progetto, per vedere l'errore completo.

**"Pubblica sul sito" fallisce** — Verifica che `GH_PAGES_REPO` e `GH_PAGES_TOKEN` in `.env` siano corretti e che il token non sia scaduto. Lo snapshot locale non viene perso in caso di errore.

## Sicurezza e privacy

- Questo repository è e deve restare **privato**: contiene dati personali dei musicisti.
- Non committare mai `.env`, il database, i CSV reali o i backup (già esclusi da `.gitignore`).
- L'applicazione è raggiungibile, per impostazione predefinita, **solo dal tuo PC** (`127.0.0.1`).
- Esegui un backup prima di ogni operazione delicata.

## Sviluppo (facoltativo)

Per modificare il codice invece di limitarti a usarlo, consulta `docs/03-guida-passo-passo.md` e `AGENTS.md`: descrivono un ambiente di sviluppo nativo (senza Docker, per un ciclo più rapido) e come collaborare efficacemente con un assistente AI su questo progetto. Lo script **`dev.bat`** avvia backend e frontend in modalità sviluppo, con ricaricamento automatico.
