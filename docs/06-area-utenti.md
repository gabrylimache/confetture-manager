# 06 — Area utenti e nuovo processo (bozza)

> Stato: **in definizione** (2026-12-26). Decisioni in §7, fette di lavoro in §9. Sostituisce, quando sarà completa, il flusso Google Form → Google Sheet → CSV → GitHub Pages descritto in `PRD_v2.md`, `03-guida-passo-passo.md` e `04-pubblicazione-github-pages.md`.

## 1. Il cambio in breve

| | Prima | Dopo |
|---|---|---|
| Dove gira | Manager in locale (Docker) + sito statico separato su GitHub Pages | **Un unico sito** online (hosting da definire) con area admin e area utenti |
| Raccolta voti | Google Form → Google Sheet → CSV importato | **Form interno** al sito, struttura definita da noi |
| Struttura brani/strumenti | Apps Script che esporta la struttura del Google Form | Definita nel sito (dettagli da approvare in fetta 2) |
| Pubblicazione | Snapshot + PDF spinti su un'altra repo via token GitHub | La scaletta è consultabile direttamente nel sito; PDF generale e personale scaricabili come prima |
| Utenti | Solo l'admin | Admin + utenti con solo username |

**Fuori scope da ora:** Google Moduli, Google Sheet, Apps Script, import CSV, pubblicazione su GitHub Pages.

## 2. Accesso

- **Utenti:** prima pagina = modale con l'elenco di tutti gli utenti registrati + possibilità di aggiungerne uno (solo username). Cliccando un nome si entra come quell'utente; lo username resta in sessione (cookie). Nessuna password.
- La modale compare **ogni volta che il visitatore non ha un utente impostato nei cookie**.
- Gli utenti sono salvati nel database SQLite.
- **«Guarda solo la scaletta»** (nella modale): apre `/scaletta` senza scegliere un utente. Mostra solo l'ultima scaletta pubblicata della Confettura **attuale** (anche provvisoria, con l'etichetta), il link alla playlist e i PDF generale e personale. Da lì non si vota e non si propone; le archiviate restano riservate a chi sceglie un utente. API: `GET /api/public/current-setlist` e `/current-setlist/pdf`.
- **Gestione utenti:** solo l'admin può rinominare o eliminare un utente (`/api/site-users`). I voti di un utente eliminato restano; se ne ha nella Confettura attuale l'admin viene avvisato prima.
- **Admin:** il login attuale (username + password) resta, raggiungibile solo da un link separato (pulsante piccolo).

## 3. Confetture: attuale e archiviate

- Dopo l'accesso l'utente vede l'elenco di tutte le Confetture come **blocchi grandi**.
- È l'admin a segnare quale Confettura è **attuale**. Ce n'è **al massimo una**: segnarne una nuova come attuale archivia automaticamente la precedente, senza passaggi manuali.
- Le Confetture **archiviate non sono più modificabili** per gli utenti; l'admin può ancora modificarle e ri-segnarle come attuali (D2).
- La Confettura "8 Novembre Groove & Chill" già importata va mostrata come archiviata.

### Confettura archiviata (vista utente)

Solo lettura: la scaletta, con download del PDF generale e del PDF personale, come sul vecchio sito pubblico.

### Confettura attuale (vista utente)

1. **Se l'utente non ha ancora votato:** viene mostrato il form di voto con l'avviso che deve ancora votare. La struttura del form è da definire (D1).
2. **Se ha già votato:** vede la scaletta e può:
   - **aggiungersi** a uno strumento di un brano con un pulsante "Aggiungi me stesso" (il nome viene dalla sessione, non si scrive);
   - **aggiungere strumenti** a un brano;
   - **proporre brani nuovi**, visibili a tutti come *proposta*; anche gli altri utenti possono aggiungere strumenti alla proposta e aggiungersi.
   - Brani proposti e aggiunte di sé stessi nascono come **proposta** e vanno confermati dall'admin; gli strumenti aggiunti compaiono subito (D6).
   - Un utente **non può rimuovere** nulla: né cose inserite da altri, né sé stesso.

## 4. Admin

- Sulle proposte: **approvare, rifiutare, modificare**.
- Su **qualsiasi** brano (proposto o no): aggiungere persone, rimuovere persone, eliminare il brano.
- Segnare la Confettura attuale (§3).

## 5. Modello: utenti e musicisti

- Votando, un utente diventa musicista **di quel brano, su quello strumento, in quella Confettura** (non della Confettura in generale).
- Un'"aggiunta di sé stesso" o un voto è una *proposta* su uno slot; diventa assegnazione solo con la conferma dell'admin, a mano o tramite algoritmo (D3, D4).

## 6. Impatto su regole esistenti (`AGENTS.md`, `PRD_v2.md`)

Da aggiornare quando la specifica è chiusa:

- "Un solo admin" → admin + utenti senza password.
- Import struttura Form / CSV (IMP-*) → sostituiti dal form interno.
- Pubblicazione snapshot su GitHub Pages (PUB-*) → la scaletta si legge direttamente dal sito.
- Candidature finora private → le proposte degli utenti sono visibili a tutti. Restano private: note admin, e-mail (se ancora presenti), «Ci tengo» e massimo di brani (l'affidabilità è stata rimossa il 2026-12-26).
- Docker con porta solo su `127.0.0.1` → hosting online da definire.

## 7. Decisioni (risposte alle domande del 2026-12-26)

- **D1 — Form di voto:** sostituisce Google Moduli. Riferimenti: export della struttura (`form-structure-*.json`: per ogni brano le opzioni strumento, anche quelle senza voti, più "Altro") e CSV delle risposte. Il form interno va reso comodo e semplice; la struttura di dettaglio va proposta e approvata (fetta 2).
- **D2 — Archiviate:** l'admin **può** ancora modificare una Confettura archiviata e **può** ri-segnarla come attuale. Per gli utenti le archiviate sono in sola lettura.
- **D3 — Algoritmo:** resta, **solo lato admin**. Rivisto il 2026-12-26 (`01-algoritmo.md`): niente affidabilità; dal form arrivano «Ci tengo» (max 4 brani) e il massimo di brani; rotazione, sorteggio riproducibile e motivo di ogni scelta.
- **D4 — Più proposte sullo stesso slot:** sì. L'utente vede "proposto"; la conferma arriva solo dall'admin (a mano o lanciando l'algoritmo).
- **D5 — Proposta rifiutata:** sparisce per gli utenti; l'admin la vede marcata come rifiutata.
- **D6 — Strumento aggiunto da un utente:** compare subito, senza approvazione.
- **D7 — Gestione utenti:** l'admin può rinominare ed eliminare utenti. Unico controllo: lo username non deve essere già presente identico ("Gonza" e "gonza" sono ammessi).
- **D8 — Musicisti già importati:** solo per i test locali, i musicisti della Confettura 8 Novembre diventano utenti della modale. In produzione si parte da zero.
- **D9 — Hosting:** macchina gestita interamente da noi; backup, hashing e sicurezza sono a nostro carico e vanno progettati (fetta dedicata).
- **D10 — Confettura attuale:** la segna l'admin.

## 8. Modello dati (scelte di implementazione)

- Nuova tabella `site_users` (`id`, `username` unico, `created_at`): gli utenti della modale. Separata da `users` (admin, con password).
- `musicians.site_user_id` (nullable): collega il musicista di una Confettura all'utente. Un utente diventa musicista di una Confettura quando vota o si aggiunge.
- "Attuale" = `confetture.is_public_current`. Segnarne una come attuale azzera il flag sulle altre nella stessa transazione.
- Sessione utente: chiave `site_user_id` nel cookie di sessione, distinta da quella dell'admin (`user_id`).
- Vista delle archiviate: ultimo snapshot pubblicato della Confettura; i PDF si generano al volo da quello snapshot.
- Previsto per le fette successive: proposte = `applications` con nuova origine `user` e stato (`pending` / `rejected`); brani proposti = `songs` con stato e autore; strumenti aggiunti dagli utenti = `instrument_slots` con autore.

## 9. Fette di lavoro

1. **Utenti e accesso** — `site_users`, modale, sessione, elenco Confetture a blocchi, vista archiviata (scaletta + PDF), Confettura attuale con auto-archiviazione, area admin spostata sotto `/admin`. *(fatta il 2026-12-26)*
2. **Form di voto interno** — form utente, "devi ancora votare", votazioni aperte/chiuse dall'admin. *(fatta il 2026-12-26, vedi §10)*
3. **Scaletta modificabile** — "Aggiungi me stesso", aggiunta strumenti, proposte di brani. *(in corso dal 2026-12-27, vedi §11)*
4. **Moderazione admin** — approva/rifiuta/modifica proposte, gestione utenti, algoritmo sui voti interni.
5. **Messa online** — hosting, backup, sicurezza; rimozione del flusso Google/CSV/GitHub Pages; aggiornamento di `AGENTS.md`, PRD e guide.

## 10. Proposta — fetta 2: form di voto interno

> Stato: **approvata** (2026-12-26). Decisioni F1–F8 in §10.6.

### 10.1 Da cosa partiamo (Google Moduli)

Dall'export `form-structure-Confetture_Rock_60_70.json` e dal CSV delle risposte:

| Domanda del Google Form | Tipo | Dove finisce oggi | Nel form interno |
|---|---|---|---|
| "Quali strumenti vorresti suonare/canti?" | testo libero | `musicians.declared_instruments_raw` | Scelta rapida a bottoni (famiglie) + testo libero facoltativo |
| "Nome e Cognome" | testo | `musicians.full_name` | **Sparisce**: il nome è quello dell'utente in sessione |
| Indirizzo email | automatico | `musicians.email` | **Sparisce**: non serve più e non raccogliamo dati privati |
| Un brano = una domanda a caselle (es. "Have a Cigar": Batteria, Basso, Voce…) + "Altro" | checkbox + testo | `applications` (una per slot) + `application_comments` (testo di "Altro") | Un brano = una card con un bottone per strumento + nota facoltativa |
| "Dubbi o commenti?" | paragrafo | finiva nelle note admin del musicista | Campo "Commento generale" |

Dal CSV si vede che "Altro" veniva usato soprattutto per **note** ("G maj", "(con Aurora)", domande all'admin), non per strumenti nuovi: per questo diventa una nota per brano.

### 10.2 Struttura (lato admin)

- I brani e i loro strumenti si creano nell'area admin con le funzioni che esistono già: "brano manuale" e "aggiungi slot" (`/api/confetture/{id}/structure/manual-song`, `/api/songs/{id}/slots`). Famiglia, obbligatorietà e voce/non voce restano come oggi.
- Il form mostra **tutti i brani non nascosti** della Confettura attuale, nell'ordine della scaletta, con **tutti** i loro strumenti (anche quelli che nessuno ha ancora votato).

### 10.3 Il form (lato utente)

```
┌──────────────────────────────────────────────────────────┐
│  ⚠ Devi ancora votare per «Confettura …»                 │
│                                                          │
│  1. Cosa suoni?                                          │
│     [Batteria] [Basso] [Voce✓] [Chitarra✓] [Tastiere] …  │
│     Altro (facoltativo): [______________]                │
│                                                          │
│  2. Brani            ☑ mostra solo i brani con i miei    │
│                        strumenti          12 brani su 34 │
│  ┌────────────────────────────────────────────────────┐  │
│  │ Have a Cigar                                       │  │
│  │ [Batteria] [Basso] [Voce✓] [Chitarra Principale]   │  │
│  │ [Chitarra Supporto✓] [Tastiere]                    │  │
│  │ + Aggiungi una nota                                │  │
│  └────────────────────────────────────────────────────┘  │
│  …                                                       │
│  3. Commento generale (facoltativo) [______________]     │
│                                                          │
│ ─────────────────────────────────────────────────────── │
│  Hai scelto 5 strumenti in 4 brani        [ Invia voto ] │  ← barra fissa in basso
└──────────────────────────────────────────────────────────┘
```

- **Bottoni al posto delle caselle**: un tocco seleziona o deseleziona uno strumento. Su telefono sono più comodi delle checkbox.
- **Bottoni "Cosa suoni?"**: sono le famiglie effettivamente presenti negli strumenti dei brani mostrati (quelle decise dall'admin nella pagina Famiglie), non un elenco fisso.
- **Filtro "solo i miei strumenti"**: usa le famiglie scelte al punto 1 (per esempio "Chitarra" mostra Chitarra Principale, Acustica, Supporto…). Attivo di default, si può spegnere per vedere tutto.
- **Contatore e invio** sempre visibili in basso; prima di inviare, un riepilogo dei brani scelti.
- Nessuna bozza salvata nel browser: `AGENTS.md` vieta `localStorage` per i dati di dominio. Le scelte vanno inviate prima di lasciare la pagina.

### 10.4 Cosa succede all'invio

In una sola transazione:

1. Si crea il **musicista** della Confettura legato all'utente (`musicians.site_user_id`), con nome = username, strumenti dichiarati e commento generale.
2. Ogni strumento selezionato diventa una **candidatura** (`applications`, nuova origine `form`). Per gli utenti appare come *proposto*; diventa assegnazione solo con l'admin o con l'algoritmo (D3, D4).
3. Ogni nota per brano diventa una `application_comment`.
4. Si salva la data del voto (`musicians.voted_at`): da quel momento la Confettura mostra la scaletta (fetta 3) invece del form.

L'algoritmo continua a leggere le stesse tabelle di oggi, quindi funziona sui voti interni senza modifiche.

### 10.5 Modifiche al modello dati

- `musicians.voted_at` (data/ora, nullable) e `musicians.general_comment` (testo).
- `applications.source`: si aggiunge il valore `form`.
- Nessuna tabella nuova.

### 10.6 Decisioni (fetta 2)

- **F1 — Dopo l'invio:** non si toglie nulla. L'utente può riaprire il form e **aggiungere** scelte; quelle già inviate restano selezionate e bloccate. Lo stesso vale per strumenti dichiarati, note per brano e commento generale: ciò che è stato inviato non si modifica, si può solo aggiungere ciò che manca.
- **F2 — Chiusura:** le votazioni le apre e chiude l'admin (`confetture.voting_open`). A votazioni chiuse il form non accetta invii.
- **F3 — Voto vuoto:** ammesso; l'utente risulta comunque come uno che ha votato.
- **F4 — Strumenti nel form:** non si aggiungono dal form, solo dalla scaletta (fetta 3).
- **F5 — Import JSON di Google Moduli:** resta come scorciatoia per l'admin.
- **F6 — "Cosa suoni?":** bottoni per famiglia + testo libero facoltativo.
- **F7 — Limite di brani:** nessuno.
- **F8 — Brani nuovi:** si propongono solo dalla scaletta (fetta 3).
- **Musicista già esistente:** se nella Confettura c'è già un musicista con lo stesso nome dell'utente e non è collegato a nessuno (es. creato dall'admin), al primo invio viene collegato all'utente; se è già di un altro utente, l'invio è rifiutato.

## 11. Fetta 3 — voto alla cieca, poi scaletta in chiaro (decisa il 2026-12-27)

### 11.1 Due momenti, una volta sola

1. **Primo accesso → form alla cieca.** Finché l'utente non ha inviato il primo voto (`musicians.voted_at` vuoto) vede solo il form di §10: nessun nome, colore o voto degli altri. "Prima volta" vuol dire *fino al primo invio*: chi apre e chiude senza inviare ritrova il form.
2. **Dopo il primo invio → solo la scaletta in chiaro.** Il form non si rivede più. Dalla scaletta si fa tutto quello che si faceva nel form, vedendo anche i voti degli altri:
   - proporsi su uno strumento ("+", con conferma);
   - "Ci tengo" (max 4, solo su brani dove si è proposto) e nota per brano;
   - "Il mio voto": strumenti dichiarati, massimo di brani, commento generale;
   - proporre una canzone.
   Ogni azione si invia subito, con una piccola conferma; resta la regola F1 (si aggiunge, non si toglie). A votazioni chiuse la scaletta è solo da guardare.

### 11.2 Colori nella scaletta in chiaro

- **Verde (confermato)** solo quando il brano è **ufficialmente completo**: tutti gli slot obbligatori assegnati **e** tutte le assegnazioni del brano bloccate dall'admin. In quel brano chi non è stato scelto appare grigio barrato.
- In tutti gli altri casi ogni nome è **ambra (proposto)**, anche se l'algoritmo o l'admin l'hanno assegnato senza bloccarlo: così nessuno si sente "chiuso fuori" da un ruolo che può ancora cambiare.
- Si vedono i **nomi** di chi si è proposto, con "(tu)".

### 11.3 Proposte di canzoni

- **Chi:** ogni utente, dal form alla cieca o dalla scaletta, finché le votazioni sono aperte. Nessun limite.
- **Campi:** titolo (obbligatorio), link (facoltativo), nota (facoltativa), strumenti necessari (facoltativi). Per ogni strumento può segnare "lo suono io": diventa una **candidatura**, mai un'assegnazione.
- **Visibilità:** una proposta in attesa compare a tutti nell'elenco dei brani con l'etichetta **"Proposta"**, e gli altri possono già candidarsi.
- **Modifica ed eliminazione:** solo chi l'ha proposta, finché l'admin non decide. Togliere uno strumento o eliminare la proposta cancella anche le candidature collegate, anche di altri.
- **Admin (workspace, sezione "Canzoni proposte"):**
  - **Rifiuta** → la canzone sparisce dall'elenco degli utenti e le sue candidature vengono cancellate;
  - **Accetta** → diventa un brano ufficiale in fondo alla scaletta, con le sue candidature; titolo e strumenti si correggono dopo, come per ogni brano.
- **Storico:** in fondo alla scaletta utente, la lista "Canzoni proposte" con stato *in attesa / accettata / rifiutata*.
- Finché non è accettata, una proposta **non** entra in algoritmo, workspace principale, ordine della scaletta, struttura, snapshot e PDF.
- Una nuova proposta genera una **notifica** per l'admin.

### 11.4 Modello dati

- `songs.proposal_status`: vuoto (brano dell'admin), `pending`, `accepted`, `rejected`.
- `songs.proposed_by_musician_id` (musicista dell'utente, creato se serve) e `songs.link`; la nota va in `songs.public_notes`.
- Brano "ufficiale" = `proposal_status` vuoto o `accepted`.

### 11.4b Playlist, PDF e aggiornamento (decisi il 2026-12-29)

- L'admin inserisce un **link della playlist** nella modifica della Confettura (`confetture.playlist_url`, facoltativo). In alto nella pagina utente compare «Ascolta la playlist», visibile a tutti, anche prima del voto.
- Sempre in alto, due pulsanti PDF: **«Scaletta (PDF)»** e **«Solo i miei brani (PDF)»**. Usano l'**ultima scaletta pubblicata** dall'admin (i PDF si generano solo dagli snapshot); finché non c'è una pubblicazione restano disattivati. Sono visibili anche prima del voto (scelta esplicita: il PDF pubblicato non è il voto alla cieca).
- `GET /api/public/confetture/{id}/pdf?mine=true` usa il musicista dell'utente in sessione; senza brani risponde 404.
- Da telefono, nell'intestazione, un pulsante **«Aggiorna»** ricarica i dati della pagina.

### 11.4c Primi riscontri dagli utenti (decisi il 2027-01-01)

- **Commenti e «Ci tengo»:** l'admin li vede nel workspace, su ogni brano, sulle proposte e nella tabella Musicisti. Restano privati: mai nell'area utenti, negli snapshot o nei PDF.
- **Motivo del rifiuto:** facoltativo, massimo 500 caratteri, visibile a **tutti** gli utenti accanto a «Rifiutata». È salvato in `songs.admin_notes`, sempre vuoto finché la proposta è in attesa: così il database online non cambia struttura.
- **App installata:** riparte dall'ultima pagina aperta e ricarica i dati quando si rientra. L'indirizzo di una Confettura cancellata porta all'ultima aperta, poi a quella attuale, poi all'elenco.
- **Campanella admin:** sparisce scendendo, ricompare appena si risale.

### 11.5 Non incluso in questa fetta

- Aggiungere strumenti a un brano già ufficiale (§3, punto 2): resta da fare.
