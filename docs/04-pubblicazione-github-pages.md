# Pubblicazione dell'area pubblica su GitHub Pages

Sostituisce, per l'MVP e oltre, l'idea di un server pubblico separato (`02` §5 v2.0). **Nessun server pubblico**: un sito statico, aggiornato da un invio (push) dell'app locale al momento della pubblicazione.

## 1. Perché funziona

- GitHub Pages serve solo file statici (HTML/CSS/JS/JSON/PDF): non serve un backend online.
- Il tuo PC non deve essere raggiungibile da Internet: **l'app locale chiama GitHub**, mai il contrario.
- Sul piano gratuito, GitHub Pages richiede che il **repository sia pubblico**. Va bene: il contenuto pubblicato è già, per costruzione, quello che vuoi mostrare a tutti (PUB-3 esclude ogni dato privato).

## 2. Preparazione (una tantum, la fai tu)

1. Crea un **nuovo repository** su GitHub, **pubblico**, ad es. `confetture-pubblico` (separato dal repo privato dell'app).
2. `Settings → Pages → Build and deployment → Source: Deploy from a branch`, branch `main`, cartella `/ (root)`.
3. **Settings → Developer settings → Fine-grained personal access tokens → Generate new token**:
   - *Repository access*: **solo** `confetture-pubblico` (non "all repositories");
   - *Permissions*: **Contents: Read and write** (nient'altro);
   - scadenza: a piacere, anche lunga, essendo scoped a un solo repo innocuo.
4. Copia il token nel `.env` **locale** dell'app admin (mai nel repo pubblico):
   ```
   GH_PAGES_REPO=tuoutente/confetture-pubblico
   GH_PAGES_TOKEN=github_pat_xxxxxxxxxxxxxxxx
   ```
5. Nel nuovo repository, al primo giro, crea manualmente (o fallo creare all'AI) i file statici iniziali (§4): `index.html`, `musician.html`, `app.js`, `style.css`. Dopo questo, li aggiorna solo il codice (§3) quando serve (in pratica: mai, a meno di una modifica di design).

## 3. Cosa fa il backend al click "Pubblica sul sito"

Nuovo endpoint `POST /api/confetture/{id}/publish-to-site` (richiede login come tutte le API, SEC-4). Flusso:

1. Prende l'**ultimo snapshot** già pubblicato (PUB-2..PUB-5): questa funzione non ne crea uno nuovo, pubblica quello corrente sul sito. (Il pulsante "Pubblica" dell'admin continua a creare lo snapshot locale come oggi; "Pubblica sul sito" è un passo in più, esplicito e separato, per non inviare nulla online per sbaglio.)
2. Genera (o riusa, se già generato per lo snapshot) il **PDF generale** e un **PDF per ciascun musicista** con assegnazioni in quello snapshot (PDF-1..PDF-7).
3. Costruisce `latest.json` (§5) con i dati dello snapshot, **già filtrato** come da PUB-3 (nessun dato privato).
4. Per ciascun file da scrivere (`data/latest.json`, `pdfs/scaletta-generale.pdf`, `pdfs/scaletta-<musicista>.pdf` per ognuno), chiama le **GitHub Contents API**:
   - `GET /repos/{owner}/{repo}/contents/{path}` per leggere lo `sha` attuale del file (se esiste già, serve per l'update; se risponde 404, il file è nuovo);
   - `PUT /repos/{owner}/{repo}/contents/{path}` con corpo `{"message": "...", "content": "<base64>", "sha": "<se esisteva>", "branch": "main"}`.
5. Mostra all'admin l'esito ("Pubblicato sul sito alle 14:32") o l'errore (token scaduto, repo non raggiungibile, ecc. → messaggio chiaro, nessun dato perso: lo snapshot locale resta comunque creato).

Nessuna dipendenza da `git`: solo chiamate HTTPS (`httpx`, già una dipendenza del progetto per i test). Modulo dedicato: `backend/app/services/publish_github/`, con una funzione pura che costruisce i payload e una che li invia (così la prima è testabile senza rete).

### Pseudocodice (sintetico, per orientare l'AI)

```python
# services/publish_github/client.py
BASE = "https://api.github.com/repos/{repo}/contents/{path}"

def put_file(repo: str, token: str, path: str, content_bytes: bytes, message: str) -> None:
    url = BASE.format(repo=repo, path=path)
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"}
    sha = None
    existing = httpx.get(url, headers=headers)
    if existing.status_code == 200:
        sha = existing.json()["sha"]
    body = {
        "message": message,
        "content": base64.b64encode(content_bytes).decode("ascii"),
        "branch": "main",
    }
    if sha:
        body["sha"] = sha
    resp = httpx.put(url, headers=headers, json=body)
    resp.raise_for_status()
```

## 4. Il sito statico (repo `confetture-pubblico`)

Struttura minima:

```
confetture-pubblico/
├─ index.html       ← scaletta generale + filtro musicista + link PDF
├─ musician.html     ← (opzionale: oppure tutto in index.html con un filtro JS)
├─ app.js            ← fetch('./data/latest.json') + rendering
├─ style.css
├─ data/
│  └─ latest.json    ← sovrascritto a ogni pubblicazione
└─ pdfs/
   ├─ scaletta-generale.pdf
   └─ scaletta-<musicista>.pdf   (uno per musicista)
```

`app.js`, in sintesi: al caricamento fa `fetch('./data/latest.json')`, mostra l'intestazione (nome Confettura, data evento, "Provvisoria"/"Ufficiale", istante di pubblicazione), poi la lista dei brani con i rispettivi slot e stato (`locked` mostrato come assegnato; `tentative` con un piccolo asterisco; `open` come "da assegnare" — stessa semantica del PDF, PUB-6), un menu a tendina per filtrare per musicista (lato client, sugli stessi dati), e un link di download per ogni PDF in `pdfs/`.

Questo file può essere scritto **una sola volta** (non cambia quasi mai): non ha bisogno di build, framework, o npm. HTML+CSS+JS semplice, eventualmente con Tailwind via CDN solo qui (questo sito non è soggetto al vincolo "offline" dell'app admin, NFR-3, perché vive su Internet).

## 5. Formato di `data/latest.json`

```json
{
  "schema_version": 1,
  "confettura_name": "Confetture 2026",
  "event_date": "2026-11-21",
  "snapshot_kind": "provisional",
  "published_at": "2026-10-01T18:32:00Z",
  "songs": [
    {
      "position": 1,
      "title": "Maneater",
      "tonality": null,
      "public_notes": "",
      "slots": [
        {"display_name": "Voce", "musician": "Alarico Agazzone", "status": "locked"},
        {"display_name": "Basso", "musician": "Luca Apostoli", "status": "tentative"},
        {"display_name": "Chitarra Ritmica", "musician": null, "status": "open"}
      ]
    }
  ],
  "pdfs": {
    "general": "pdfs/scaletta-generale.pdf",
    "by_musician": {
      "Alarico Agazzone": "pdfs/scaletta-Alarico_Agazzone.pdf",
      "Luca Apostoli": "pdfs/scaletta-Luca_Apostoli.pdf"
    }
  }
}
```

Stessa origine dati dello snapshot interno (PUB-3): questo file **è** la proiezione pubblica dello snapshot, generata dal backend, non un modello dati nuovo.

## 6. Cosa NON fare (per restare semplici)

- Niente GitHub Actions per il sito: non serve nessuna build, i file sono già pronti così come li scrive il backend.
- Niente libreria `git`/`GitPython` nel container: le Contents API bastano e sono più semplici da gestire in Docker.
- Niente storico di snapshot sul sito pubblico: si sovrascrive sempre `latest.json` e i PDF (coerente con PUB-9: niente storico di Confetture cancellate; qui, niente storico di snapshot superati).
- Niente autenticazione sul sito pubblico: è pubblico per scelta, come un volantino online.

## 7. Criterio di accettazione

**A23 — Pubblicazione sul sito.** Dato uno snapshot esistente, quando l'admin preme "Pubblica sul sito" e le credenziali GitHub in `.env` sono valide, allora `data/latest.json` e i PDF nel repo pubblico vengono aggiornati entro pochi secondi (la propagazione di GitHub Pages può richiedere fino a circa un minuto in più); se il token è scaduto o il repo non è raggiungibile, l'admin vede un errore chiaro e lo snapshot locale non viene perso.

## 8. Stima dello sforzo (per pianificare, non vincolante)

| Pezzo | Dimensione approssimativa |
|---|---|
| Modulo `publish_github` (backend) | ~100–150 righe + qualche test con un finto server HTTP |
| Endpoint `publish-to-site` + pulsante nell'admin | piccolo, riusa PDF e snapshot già esistenti |
| Sito statico (`confetture-pubblico`) | ~150–200 righe totali, scritto una volta |
| Configurazione una tantum (repo, Pages, token) | 10 minuti, manuale, non riguarda il codice |

Si inserisce bene come coda della **Fase 9** della guida (`03`), dopo l'MVP locale che hai già completato.
