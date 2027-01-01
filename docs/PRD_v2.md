# PRD — Confetture Manager

**Versione:** 2.0 (sostituisce la 1.0)
**Stato:** pronto per l'implementazione, salvo conferma delle decisioni aperte (§24)
**Piattaforma:** Windows · **Admin:** uno solo · **Python:** 3.12.10
**Documenti collegati:** `01-algoritmo.md` (normativo per §10), `02-architettura-stack-docker.md`, `03-guida-passo-passo.md`, `00-valutazione-prd-v1.md`, `../AGENTS.md`

> Come leggere i requisiti: ogni requisito ha un ID breve (es. `IMP-4`). Nei prompt all'AI si può scrivere "implementa IMP-1…IMP-9" invece di incollare il testo.

---

## 1. Panoramica

Confetture Manager è una web application per preparare le assegnazioni musicali dell'evento **Confetture**. Non è un prodotto generico: è costruita solo per questo evento e il repository sarà privato.

Il sistema:

1. importa la **struttura** (brani e strumenti disponibili) del Google Form, anche per gli strumenti che nessuno ha votato;
2. importa da CSV le **risposte** dei musicisti;
3. genera una **proposta di assegnazione** con regole deterministiche;
4. mostra all'admin conflitti, brani incompleti e squilibri, e permette di correggere tutto a mano (Human-in-the-Loop);
5. produce una scaletta ordinabile e un **PDF**;
6. congela la scaletta in una **fotografia (snapshot)** provvisoria o ufficiale;
7. esporta/ripristina un backup **JSON** completo.

Il sistema **non usa intelligenza artificiale** per decidere: le regole sono deterministiche, leggibili e modificabili dall'admin.

## 2. Obiettivi e criteri di successo

**Il progetto riesce se l'admin, in una sessione di lavoro, può:**

- creare una Confettura e importare struttura + CSV senza inserire a mano gli strumenti mancanti;
- ottenere dall'algoritmo una prima scaletta *utile* (la maggior parte degli slot già assegnata, pochi conflitti reali);
- individuare subito brani incompleti, slot da decidere e musicisti sotto-assegnati;
- correggere con drag-and-drop e click, bloccare, rilanciare l'algoritmo senza perdere i blocchi, annullare l'ultima operazione;
- pubblicare uno snapshot e scaricare il PDF;
- salvare e ripristinare l'intera Confettura in JSON.

**Ordine delle priorità** (dal più al meno importante):

1. rispettare le assegnazioni bloccate;
2. completare più brani possibile;
3. garantire almeno un brano a ogni musicista che si è candidato;
4. applicare le preferenze dell'admin;
5. bilanciare il carico tra musicisti comparabili;
6. usare l'affidabilità come criterio secondario;
7. nei casi non risolvibili in modo univoco, decide l'admin.

## 3. Ambito

### 3.1 MVP (obbligatorio)

Login admin · più Confetture indipendenti · import struttura (Apps Script → JSON) o creazione manuale · assegnazione delle famiglie strumentali · import di un CSV con anteprima, mapping e validazione · modifica dei dati importati · algoritmo di assegnazione · slot da decidere e proposte extra · assegnazioni manuali, blocco, drag-and-drop, undo · dashboard e analytics · ordinamento scaletta · snapshot provvisorio/ufficiale · **PDF** (generale e per musicista) · export/import JSON · registro accessi.

### 3.2 Dopo l'MVP (l'architettura lo prevede, non è bloccante)

- Area pubblica read-only (vista web, storico, filtro per musicista, download PDF).
- Pubblicazione dell'admin locale verso un sito pubblico remoto (`APP_MODE=public`, vedi `02`).
- Import struttura diretto da URL del Form via Google Forms API (OAuth).
- Indicizzazione da parte dei motori di ricerca.

### 3.3 Escluso

Registrazione/login dei musicisti · conferma online delle proposte extra · più admin o ruoli · gestione orari, prove, conflitti personali · ottimizzazione automatica dell'ordine dei brani · medley · due esecuzioni dello stesso brano · registro di ciò che è stato realmente suonato · motivazioni obbligatorie per gli override · cronologia completa delle modifiche · calcolo automatico dell'affidabilità · livelli di competenza · qualsiasi decisione basata su IA · sincronizzazione successiva con il Form · ricerca globale · ottimizzazione mobile.

## 4. Terminologia (glossario)

| Termine | Significato |
|---|---|
| **Confettura** | L'edizione dell'evento. Ambiente indipendente. Unico termine ammesso in tabelle, variabili, endpoint. "Jam session" solo nei testi visibili all'utente. |
| **Brano** | Una canzone della scaletta. Compare una sola volta per Confettura. |
| **Slot** | Un ruolo strumentale in un brano ("Voce", "Chitarra ritmica", …). Un slot ha **al massimo un assegnatario**. |
| **Famiglia strumentale** | Raggruppamento per bilanciamento/analytics (Chitarra, Voce, Tastiere, …). Non cambia il nome dello slot. |
| **Slot vocale** | Slot con `is_vocal = true` (Voce, Cori). Regola speciale sul doppio ruolo. |
| **Candidatura** | Disponibilità già confermata: musicista + slot. Tutte valgono uguale. Non ha peso. |
| **Assegnazione** | Musicista ↔ slot. Può essere **bloccata** o no, indipendentemente dal fatto che il brano sia completo. |
| **Confermato** (brano) | ⚠️ **Non è sinonimo di "bloccato".** Un brano è confermato quando è **completo** (MUS-6: tutti gli slot obbligatori hanno un assegnatario) — gli assegnatari restano liberamente **riassegnabili** finché l'admin non blocca esplicitamente il singolo slot. "Confermato" e "completo" sono lo stesso stato, visti dal lato brano. |
| **Bloccata** (assegnazione) | Concetto **separato** e a livello di singolo slot: l'admin ha bloccato quella specifica coppia musicista↔slot; l'algoritmo e il drag-and-drop non la toccano più (ALG-3). Un brano completo può avere zero slot bloccati; un brano incompleto può averne alcuni. |
| **Slot da decidere** | Slot obbligatorio senza assegnatario che ha almeno un candidato (pareggio, doppio ruolo o rimozione manuale). |
| **Slot scoperto** | Slot senza candidati. Si gestisce con le proposte extra. |
| **Proposta extra** | Lista ordinata di musicisti da contattare *fuori dal sistema* per uno slot scoperto. Non assegna nulla da sola. |
| **Snapshot** | Fotografia immutabile della scaletta, `provisional` o `official`. |
| **Scaletta di lavoro** | Lo stato corrente e modificabile; non coincide per forza con l'ultimo snapshot. |
| **Human-in-the-Loop** | Il processo di verifica umana dell'admin (non "Man-in-the-Middle"). |

*Il termine "Master List" del PRD v1 è eliminato: si dice "struttura del Form".*

## 5. Utenti e permessi

**Admin (unico).** Fa tutto: crea/modifica/cancella Confetture, importa, corregge, esegue l'algoritmo, assegna, blocca, nasconde brani, pubblica, esporta/importa JSON, modifica Confetture passate. L'account è creato da un comando CLI (`python -m app.cli create-admin`). Password con hash Argon2, mai in chiaro.

**Pubblico.** Nessun login. Può (post-MVP) vedere l'ultimo snapshot di ogni Confettura pubblicata, filtrare per musicista, scaricare i PDF. **Non vede mai:** affidabilità, e-mail, note admin, candidature, conflitti, suggerimenti, CSV, preferenze, dati di import.

## 6. Modello di dominio

- **DOM-1** Ogni Confettura è indipendente: nessun catalogo globale; brani, slot e musicisti di Confetture diverse sono record diversi.
- **DOM-2** Il nome della Confettura è univoco. Nessuna numerazione automatica.
- **DOM-3** Il **nome del musicista** è la stringa `nome e cognome` importata, tenuta com'è (nessuna correzione automatica, nessuna fusione di varianti). Varianti ortografiche le gestisce l'admin.
- **DOM-4** L'e-mail è salvata ma non usata dalla logica; è dato privato.
- **DOM-5** Un musicista può essere marcato **organizzatore**: non conta nelle medie, nelle criticità e nella garanzia di partecipazione, ma resta assegnabile.
- **DOM-6** Il nome slot originale non viene mai normalizzato; per l'algoritmo servono `family`, `is_vocal`, `is_required`.
- **DOM-7** Un musicista può essere assegnato a più slot dello stesso brano solo alle condizioni di §7. Nel carico conta **un solo brano**.
- **DOM-8** Se servono due persone sullo stesso strumento, l'admin crea **un secondo slot** (es. "Chitarra 2"). Non esistono slot con quantità > 1.
- **DOM-9** La tonalità e i commenti liberi ("Altro" nel Form) sono legati alla coppia **(musicista, brano)**, non allo slot. Vengono conservati e mostrati all'admin; l'admin scrive poi la tonalità ufficiale del brano.
- **DOM-10** L'admin può aggiungere/eliminare candidature, aggiungere slot, rinominare slot, cambiare famiglia/obbligatorietà, in qualsiasi momento.
- **DOM-11** Eliminare uno slot o una candidatura che ha assegnazioni collegate richiede un avviso esplicito (alert), non è vietato.

## 7. Regole musicali

- **MUS-1** Un musicista può candidarsi a più slot dello stesso brano.
- **MUS-2** L'algoritmo gli assegna più slot nello stesso brano **solo se uno è vocale** (Voce/Cori) + un altro strumento. Con due slot non vocali ne assegna uno solo e segnala il caso all'admin.
- **MUS-3** L'admin può forzare a mano qualsiasi combinazione, incluso il doppio ruolo non vocale (con avviso).
- **MUS-4** Nel PDF il musicista compare accanto a **ogni** slot che ricopre.
- **MUS-5** Slot simili (Chitarra principale/ritmica) restano distinti per l'assegnazione; per carico e analytics contano come stessa famiglia. L'algoritmo non sposta mai una candidatura da uno slot a un altro.
- **MUS-6** Ogni slot è **obbligatorio** o **facoltativo** (modificabile dall'admin). Brano **completo** = tutti gli slot obbligatori assegnati.
- **MUS-7** Brano **quasi completo** (regola `almost_rule = auto`, default): manca un solo slot obbligatorio non vocale, oppure mancano esattamente *Basso* e *Batteria* (famiglie). Con `almost_rule = strict` un brano è solo completo o incompleto. Casi speciali si gestiscono rendendo facoltativo lo slot.
- **MUS-8** L'admin può **validare manualmente** un brano incompleto come pubblicabile (`is_admin_validated`). Non lo rende "completo".
- **MUS-9** Un brano senza slot vocali è ammesso (strumentale). Uno slot voce obbligatorio mancante è evidenziato in giallo.
- **MUS-10** Un brano **nascosto** resta nel database, con candidature e assegnazioni, non è elaborato dall'algoritmo, non conta nel carico, non compare in snapshot e PDF. Reversibile.

## 8. Importazione

### 8.1 Flusso

1. Crea la Confettura (nome, data, URL del Form opzionale).
2. **Importa la struttura** (8.2) oppure creala a mano (8.3).
3. Schermata **Famiglie**: rivedi famiglia / vocale / obbligatorietà proposti per ogni slot (8.4).
4. Carica il **CSV**.
5. **Mapping**: per ogni colonna del CSV, l'admin indica il ruolo — *nome*, *e-mail*, *strumenti dichiarati (testo libero)*, *commento generale* (IMP-17), *brano* (associata a un brano della struttura), oppure *ignora*. Nessun ordine è assunto: nel CSV reale gli "strumenti dichiarati" precedono il nome e l'ultima colonna è quasi sempre un commento generale, non un brano. Per le colonne-brano con intestazione probabilmente corrotta, il sistema propone la riparazione (IMP-12) prima dell'abbinamento.
6. **Anteprima e validazione**; correggi gli errori.
7. **Approva** l'importazione.

### 8.2 Struttura del Form

- **IMP-1** Percorso principale MVP: lo script `apps-script/export-form-structure.gs`, eseguito dall'admin sul proprio Form, produce un file **JSON di struttura**; l'admin lo carica nell'app. Nessuna credenziale Google nell'app.
- **IMP-2** Il JSON contiene, per ogni domanda: id item, titolo, tipo, ordine, opzioni checkbox, flag "altro". Solo le domande checkbox selezionate come brani diventano brani; **ogni opzione diventa uno slot**.
- **IMP-3** Gli ID di Google esistono per domande/item, **non per le opzioni** (le opzioni sono identificate solo dal testo). Perciò: l'ID item serve per riconoscere il brano; lo slot si lega al testo dell'opzione **al momento dell'import**; dopo l'import gli ID interni dell'app (`slot_id`) sono l'unico riferimento.
- **IMP-4** Nessuna sincronizzazione successiva con il Form. Le modifiche fatte nell'app non vengono mai sovrascritte.
- **IMP-5** (post-MVP) Import diretto da URL con Forms API + OAuth.

### 8.3 Creazione manuale

- **IMP-6** Se non c'è il JSON, l'admin crea brani e slot a mano (titolo, note, slot, nome, obbligatorietà, famiglia). Il flusso CSV funziona identico.

### 8.4 Famiglie e slot vocali

- **IMP-7** Alla creazione degli slot il sistema **propone** `family`, `is_vocal` e `is_required` con parole chiave (`voce|cant|vocal` → Voce, vocale; `cori|coro` → Cori, vocale; `chitarr` → Chitarra; `batter` → Batteria; `bass` → Basso; `tastier|piano|synth|organo` → Tastiere; `sax` → Sax; altrimenti famiglia = nome originale; **`opzional`** nel testo → `is_required = false`, es. `Chitarra 2 (opzionale)` — verificato nel Form reale). L'admin conferma o corregge in **una tabella unica** prima di procedere. La regola non modifica mai il nome dello slot.
- **IMP-8** "Voce F (+3 rispetto all'originale)" è uno slot vocale con nome completo conservato; la variazione non è dato strutturato.

### 8.5 CSV

Il CSV è scaricato a mano da Google Sheets collegato al Form (UTF-8, separatore virgola, campi con virgole tra virgolette). **Verificato su un export reale** (settembre 2026): l'ordine tipico delle colonne è `Informazioni cronologiche, Indirizzo email, <domanda testuale libera "che strumenti suoni">, Nome e Cognome, <brano 1>, <brano 2>, …, <domanda finale di commenti liberi>`. Cioè: **la colonna con la domanda a testo libero sugli strumenti viene prima del nome**, e **l'ultima colonna del form è quasi sempre un commento generale**, non un brano. Il mapping (8.1 punto 5) deve quindi gestire colonne in **qualsiasi ordine e ruolo**, non assumerne uno fisso.

- **IMP-10** Il parser rispetta virgolette e virgole quotate, preserva celle vuote e commenti liberi, gestisce Unicode (anche BOM).
- **IMP-11** **Selezioni multiple nella stessa cella:** il testo della cella va confrontato con le **opzioni note di quel brano/slot** (match dell'opzione più lunga per prima, poi si consuma il testo), non spezzato ciecamente su `, `, perché alcuni nomi di strumento contengono virgole (verificato: es. `Chitarra Arpeggio, Chitarra 2 (opzionale)` è **un'unica opzione**, non due). **Le opzioni sono specifiche del singolo brano**: non esiste né serve un catalogo globale degli strumenti — lo stesso ruolo può chiamarsi `Chitarra 2`, `Chitarra 2 (Solo)`, `Chitarra 2/solo` o `Chitarra Principale/Solo` in brani diversi, e ciascuno resta lo slot che è (DOM-6). Il testo residuo non riconosciuto è trattato come opzione "Altro"/commento legato a quella coppia (musicista, brano) (DOM-9), non come errore — es. `Voce, Se possibile un semitono sotto` → candidatura Voce + commento `Se possibile un semitono sotto`.
- **IMP-12** Testo corrotto da doppia codifica (es. `Ã¨`, `â€™`, tipico di UTF-8 riletto come Latin-1/cp1252) può comparire **sia nelle celle sia nelle intestazioni delle colonne-brano** (verificato: `SÃ¬, si puÃ²`, `CuccurucucÃ¹`, `dignitÃ `). Il sistema tenta una **riparazione automatica** (ri-decodifica) e la **propone** all'admin nello step di mapping, brano per brano; l'admin conferma o corregge a mano prima di procedere. Nessuna riparazione viene applicata senza conferma.
- **IMP-13** Ogni Confettura ha **un solo CSV attivo**. Il CSV originale viene salvato **nel database** (testo + hash SHA-256 + nome file). Le correzioni producono una copia di lavoro; l'originale resta intatto. Sostituire il CSV = operazione esplicita "Ripristina importazione" con avviso di perdita delle elaborazioni derivate.
- **IMP-14** Il collegamento colonna CSV ↔ brano avviene per **testo dell'intestazione** (dopo l'eventuale riparazione di IMP-12), confermato dall'admin nel mapping e salvato in `mapping_json` (il CSV non contiene ID).
- **IMP-15** Timestamp ed e-mail vengono letti e salvati ma non hanno alcun ruolo nelle regole. Il formato del timestamp osservato (`12/09/2026 1.34.47`, ora con punti, senza zero iniziale) è trattato come **testo libero**, mai analizzato o convertito in data.
- **IMP-16** Nessun report riepilogativo di righe ignorate; solo errori bloccanti con riga/colonna.
- **IMP-17** **Colonna di commenti generali** (l'ultima domanda del Form, tipicamente "Dubbi o commenti?"): nel mapping l'admin la marca esplicitamente come *commento generale del musicista* (non una colonna-brano). Il suo testo è salvato su `musicians.admin_notes` in sola lettura come "commento del musicista in fase di import" (l'admin può poi modificarlo). Distinta dal commento per-brano di DOM-9/IMP-11.
- **IMP-18** Nome e ogni valore di cella sono **tagliati** (trim) degli spazi a inizio/fine prima di qualunque confronto o salvataggio (verificato: `"persona cinque "`, `"Chitarra elettrica "`, `"Voce, Se possibile un semitono sotto "`). Non si modifica altro (maiuscole/minuscole restano come scritte, DOM-3).

### 8.6 Errori bloccanti

L'**intera** importazione si blocca (nessuna riga scritta) se c'è almeno uno di questi errori. Ogni errore indica riga/colonna e permette la correzione manuale e la rivalidazione:

riga non interpretabile · musicista duplicato (stesso nome) · secondo invio dello stesso musicista · colonna-brano non associabile alla struttura · strumento non presente nella struttura · candidatura duplicata · colonna obbligatoria non mappata · configurazione CSV non valida.

Un nome nuovo non presente altrove è solo una segnalazione. Quando si elimina dalla struttura qualcosa a cui sono legate candidature: alert.

## 9. Affidabilità e parametri del musicista

> **Superato il 2026-12-26:** REL-1, REL-2 e REL-3 sono stati rimossi (l'affidabilità non esiste più). Al loro posto: massimo di brani e «Ci tengo» dichiarati dal musicista, rotazione e sorteggio riproducibile. Vale `docs/01-algoritmo.md` (revisione 2026-12-26). REL-4 resta.

- **REL-1** Punteggio **manuale** dell'admin, per musicista e per Confettura; scala **0–10, default 5**; mai ereditato; mai calcolato; visibile solo all'admin; modificabile sempre; senza motivazione.
- **REL-2** Usata per: ordinare le proposte extra; come **ultimo** criterio nelle scelte tra candidati.
- **REL-3** Un'affidabilità bassa **non esclude** un candidato: se è l'unico, viene assegnato.
- **REL-4** **Soglia indicativa** (`suggested_song_limit`, opzionale, per Confettura): non è un vincolo; superarla produce solo un avviso giallo. Se assente, vale solo il bilanciamento relativo. Le proposte extra non confermate non contano.

## 10. Algoritmo

Il documento **`01-algoritmo.md` è normativo** (fasi, chiavi di confronto, pseudocodice, casi di prova). Qui i principi non negoziabili:

- **ALG-1** Deterministico: stessi dati e stesse decisioni admin ⇒ stesso risultato. Nessuna casualità, nessun seed.
- **ALG-2** Nessuna scelta nascosta tra candidati (né ID, né ordine alfabetico, né ordine di candidatura). Se dopo tutte le regole due candidati sono ancora pari, lo slot resta **da decidere**. (Unica eccezione: la funzione **opt-in** "Risolvi pareggi rimasti", esplicita, visibile e annullabile — vedi `01` e D-03.)
- **ALG-3** Le assegnazioni **bloccate** non cambiano mai.
- **ALG-4** Il rilancio ricostruisce da zero tutto ciò che **non** è bloccato; non modifica snapshot né candidature.
- **ALG-5** Il carico di un musicista = numero di **brani distinti** assegnati (voce + chitarra nello stesso brano = 1 brano, 2 slot).
- **ALG-6** Nessun peso del voto, nessun livello tecnico, nessun ordine cronologico.
- **ALG-7** Non assegna mai un musicista a uno slot per cui non si è candidato. Le proposte extra sono solo liste.
- **ALG-8** Non ottimizza l'ordine della scaletta.
- **ALG-9** Quando gli obiettivi sono in conflitto (es. garantire un brano a un musicista vs. completare un brano) **non sceglie**: segnala una criticità all'admin.

## 11. Slot scoperti e proposte extra

- **EXT-1** Per ogni slot scoperto (o da riempire) il sistema genera una **lista ordinata** di musicisti idonei; non assegna nulla.
- **EXT-2** Idoneità: il musicista ha almeno una candidatura su uno slot della **stessa famiglia** in un altro brano; non ha già uno slot non vocale nello stesso brano.
- **EXT-3** Ordine: fascia di affidabilità (valore arrotondato, alta prima) → carico inferiore rispetto alla media della famiglia → pari merito mostrati affiancati. Chi è sopra la media/soglia riceve un badge di avviso.
- **EXT-4** L'admin può aggiungere manualmente **qualsiasi** musicista, anche fuori lista.
- **EXT-5** Il contatto avviene fuori dal sistema. L'admin può scrivere una **nota libera** sullo slot; poi assegna il musicista. L'assegnazione è a tutti gli effetti normale (l'informazione "extra" non si conserva) e può essere bloccata.
- **EXT-6** Nessuno stato "rifiutata/scaduta/annullata", nessuna scadenza, nessun limite di contatti. Le liste si ricalcolano dopo ogni modifica e non sono salvate.

## 12. Workflow, snapshot, pubblicazione

- **PUB-1** La **scaletta di lavoro** è sempre lo stato corrente.
- **PUB-2** "Pubblica" crea uno **snapshot immutabile**, `provisional` o `official`, con data/ora.
- **PUB-3** Contenuto dello snapshot: ordine, brani visibili (non nascosti), titolo, note pubbliche, tonalità, e per ogni slot `{nome, assegnatario, stato}` con stato **`locked`** (assegnazione bloccata), **`tentative`** (assegnata ma non bloccata, quindi ancora modificabile in futuro) o **`open`** (nessun assegnatario). Questo stato riguarda il **singolo slot**, non va confuso con "brano completo/confermato" (MUS-6), che è un concetto a parte: un brano completo può avere tutti gli slot `tentative`. Nessun dato privato.
  > Nota terminologica: nella v2.0 questi stati erano chiamati `confirmed/tentative/open`; rinominato `confirmed` → `locked` per non confondere con "brano confermato" (che significa "completo", non "bloccato"). Se il codice esistente usa già `confirmed`, va solo rinominato.
- **PUB-4** Modificare la scaletta di lavoro **non** cambia mai lo snapshot. Una nuova pubblicazione crea un nuovo snapshot; i precedenti restano internamente.
- **PUB-5** Il PDF è generato **solo** da uno snapshot (l'ultimo), mai dalla bozza.
- **PUB-6** Il PDF marca "Provvisoria" bene in vista; gli slot `tentative` sono resi in modo distinguibile anche in bianco e nero (es. corsivo + asterisco); gli `open` come "da assegnare".
- **PUB-7** Le pagine pubbliche (post-MVP) usano lo stesso snapshot.
- **PUB-8** Una Confettura è "pubblica corrente" con un flag; le altre sono "in preparazione". Se ne possono preparare più insieme.
- **PUB-9** Cancellare una Confettura elimina tutto (dati, snapshot, CSV). Le Confetture cancellate non compaiono mai nello storico.

## 13. Interfaccia amministrativa

Stack UI: React + shadcn/ui (vedi `02`). Desktop-first, mobile non richiesto.

### 13.1 Schermate

1. **Home**: elenco Confetture (in preparazione / pubblica corrente), "Nuova Confettura", import JSON, registro accessi.
2. **Wizard di import** (§8.1).
3. **Workspace della Confettura** (schermata principale):
   - intestazione + azioni: *Esegui algoritmo*, *Annulla*, *Pubblica*, *PDF*, *Esporta JSON*;
   - blocco **analytics** (§14);
   - elenco **musicisti** (chiuso di default);
   - **scaletta** (la parte più importante): brani compatti espandibili;
   - **pannello laterale candidati** (Sheet).
4. **Impostazioni Confettura**: parametri, famiglie, ripristino import.

### 13.2 Brano

- **Compatto:** posizione, titolo, stato (completo / quasi / incompleto / validato / nascosto), slot coperti/obbligatori, indicatori, visibilità.
- **Espanso:** ogni slot con assegnatario; le **altre candidature** come chip secondari **cliccabili per assegnare**; proposte extra; blocco; note; tonalità; obbligatorio/facoltativo; controlli manuali.

### 13.3 Colori

| Colore | Significato |
|---|---|
| Rosso | brano incompleto; musicista senza brani o con troppo pochi |
| Giallo | voce mancante; carico elevato; altro avviso non bloccante |
| Verde | brano completo |
| Grigio | brano nascosto |
| Blu | assegnazione bloccata |
| Arancione | slot da decidere (pareggio / doppio ruolo) |

Il colore non è mai l'unico segnale: sempre anche icona o testo.

### 13.4 Filtri

Tutti i brani · incompleti · quasi completi · slot da decidere · nascosti · musicisti senza assegnazioni · musicisti con pochi brani (1–2 assegnazioni; senza brani è un filtro separato) · sopra la soglia personale (solo se impostata) · famiglia strumentale · musicista.

### 13.5 Drag-and-drop e click

- **UI-1** Obbligatorio nell'MVP (JS: `@dnd-kit`). Consente: candidato → slot; sostituzione; **scambio** tra due assegnatari (la candidatura del sostituito resta); riordino dei brani.
- **UI-2** Vietato: modificare un'assegnazione bloccata; trascinare elementi di un'altra Confettura; creare **doppi ruoli non vocali** senza avviso. Operazione non valida ⇒ annullata + messaggio.
- **UI-3** Il click su un chip candidato assegna (stessa validazione del drag). Non serve un'altra alternativa a pulsanti.
- **UI-4** La **validazione è sempre lato server**; il client mostra l'esito. Dopo ogni modifica lo stato derivato (carichi, stati, liste extra) è ricalcolato dal server.
- **UI-5** Assegnare a mano un musicista non lo blocca automaticamente. È disponibile un comando **"Blocca tutte le assegnazioni dei brani completi"** per proteggere il lavoro prima di rilanciare l'algoritmo.

### 13.6 Undo

- **UI-6** Annulla almeno l'ultima operazione su: spostamento, sostituzione, riordino, blocco/sblocco, visibilità, assegnazione manuale, **esecuzione dell'algoritmo**, "Risolvi pareggi". Implementazione: snapshot dello stato di lavoro prima di ogni operazione, ultimi 20 conservati (`undo_states`). L'avviso dice **che cosa** è stato annullato. I voti e le proposte degli utenti non si annullano mai: si tolgono solo le candidature aggiunte dall'admin, e uno slot aggiunto resta se qualcuno si è già candidato (2027-01-01).
- **UI-7** Dopo il rilancio dell'algoritmo, un avviso riassume il cambiamento ("N assegnazioni modificate") con pulsante *Annulla*.

## 14. Dashboard e analytics

**Brani:** totali · completi (n e %) · quasi completi · con 1 slot mancante · con 2 slot mancanti · senza voce · incompleti · nascosti · pubblicati.
**Musicisti** (esclusi gli organizzatori): totali · con ≥1 brano · senza brani · con un solo brano · sotto la media della famiglia · sopra la soglia · rapporto assegnati/candidature · distribuzione del carico per famiglia.

- **ANA-1** *Media famiglia* `avg_load(F)` = media dei carichi (brani distinti) dei musicisti candidati ad almeno uno slot della famiglia F.
- **ANA-2** Un musicista è **sotto la media** solo se il suo carico è inferiore al **minimo** delle medie delle sue famiglie (quindi un polistrumentista già molto impegnato non risulta sotto-assegnato).
- **ANA-3** Musicista **critico (rosso)**: candidature ≥ 1 e carico 0; oppure carico < `min(candidature, FLOOR)` (FLOOR = 3, parametro).
- **ANA-4** Musicista **carico alto (giallo)**: carico > soglia personale, se impostata; altrimenti carico > `1.5 × avg_load` della sua famiglia principale + 1 (parametro).
- **ANA-5** Per musicista si mostrano sempre carico, candidature e rapporto assegnati/candidature; "assegnati/soglia" solo se la soglia esiste.

## 15. PDF

- **PDF-1** Origine: solo ultimo snapshot (PUB-5). Non conservato nel database.
- **PDF-2** A4 verticale, multipagina, stampabile e leggibile in bianco e nero, numeri di pagina, nome Confettura, data evento, istante di generazione, dicitura **Provvisoria/Ufficiale**, ordine ufficiale della scaletta. Nessun logo.
- **PDF-3** Per ogni brano: posizione, titolo (incl. note nel titolo), tonalità, note pubbliche, elenco slot con musicista (tutti, anche se molti), slot `open`, slot `tentative` (PUB-6). Nessun brano nascosto.
- **PDF-4** Nomi: completi di default; abbreviati come *iniziale del primo token + resto* (`G. Limache`) **solo** se manca spazio. Il campo `short_name` del musicista permette all'admin di correggere i casi ambigui (es. "Maria Grazia De Luca").
- **PDF-5** **PDF personale:** filtro per musicista; contiene intestazione, nome, solo i suoi brani, posizione nella scaletta generale, strumenti assegnati, note pubbliche, stato provvisorio/ufficiale. Nel PDF personale compaiono solo assegnazioni `locked` e `tentative` di quel musicista.
- **PDF-6** Nome file: `Scaletta_<Provvisoria|Ufficiale>_Confetture_<nome>.pdf`; personale: `…_<musicista>.pdf`. Caratteri non validi sostituiti.
- **PDF-7** Libreria: ReportLab.

## 16. Area pubblica (post-MVP)

Vista read-only dell'ultimo snapshot; provvisorio segnalato; filtro per musicista; download PDF generale e personale; storico delle Confetture (solo ultimo snapshot di ciascuna, mai le cancellate); nessun orario; nomi completi; indicizzabile solo se facile (meta tag/robots configurabili). Dati mostrati: quelli dello snapshot, nient'altro. Richiesta di rimozione di un musicista: cancellazione manuale + nome fittizio nelle pubblicazioni successive; rigenerare lo snapshot.

## 17. Backup JSON

- **BKP-1** Esportazione di una Confettura: metadati, struttura (brani, slot con famiglia/vocale/obbligatorietà), musicisti (con e-mail, affidabilità, soglia, note), candidature, commenti, preferenze, assegnazioni con blocchi, ordine, visibilità, note, snapshot pubblicati, CSV originale e di lavoro, mapping.
- **BKP-2** Il file ha `schema_version` e `app_version`. Gli ID nel file sono chiavi locali: all'import si creano nuovi ID.
- **BKP-3** Import: valida versione schema, campi obbligatori, integrità dei riferimenti, **unicità del nome** (se esiste, l'admin sceglie un altro nome; mai sovrascrittura silenziosa), compatibilità.
- **BKP-4** Il JSON contiene e-mail: trattarlo come file riservato. L'endpoint richiede login.
- **BKP-5** Backup del database: comando `python -m app.cli backup` (usa l'API di backup di SQLite, copia coerente) e backup automatico **prima di ogni migrazione**.

## 18. Modello dati

Nomi in inglese, `snake_case`, senza accenti. SQLite ora, compatibile con una futura migrazione a PostgreSQL. **Attivare `PRAGMA foreign_keys = ON` a ogni connessione** (in SQLite è spento di default; senza, i `ON DELETE CASCADE` non funzionano).

```
users(id, username UNIQUE, password_hash, created_at, last_login_at, is_active)
admin_access_logs(id, user_id NULL, username_attempted, event['login_ok'|'login_fail'|'logout'], at, ip_address)

confetture(id, name UNIQUE, event_date, form_url NULL,
           is_public_current BOOL DEFAULT 0,      -- al massimo una true (indice univoco parziale)
           created_at, updated_at)

imports(id, confettura_id UNIQUE → confetture CASCADE,
        form_structure_json, structure_imported_at,
        csv_filename NULL, csv_sha256 NULL, original_csv_text NULL, working_csv_text NULL,
        mapping_json NULL, csv_imported_at NULL, validated_at NULL)

songs(id, confettura_id → CASCADE, source_item_id NULL,
      title, position, tonality NULL, public_notes, admin_notes,
      almost_rule['auto'|'strict'] DEFAULT 'auto',
      is_hidden, is_admin_validated, created_at, updated_at)

instrument_slots(id, song_id → CASCADE,
                 source_option_label NULL,          -- testo originale dell'opzione (nessun ID esiste)
                 display_name, family, is_vocal, is_required, position, admin_notes)

musicians(id, confettura_id → CASCADE, csv_import_id NULL → imports SET NULL,
          full_name, short_name NULL, email NULL,
          declared_instruments_raw, reliability REAL DEFAULT 5,
          suggested_song_limit NULL, is_organizer DEFAULT 0, admin_notes,
          created_at, updated_at, UNIQUE(confettura_id, full_name))

applications(id, musician_id → CASCADE, instrument_slot_id → CASCADE,
             source['csv'|'admin'], created_at, UNIQUE(musician_id, instrument_slot_id))

application_comments(id, musician_id → CASCADE, song_id → CASCADE, text,
                     UNIQUE(musician_id, song_id))

admin_preferences(id, musician_id → CASCADE, song_id → CASCADE, UNIQUE(musician_id, song_id))

assignments(id, instrument_slot_id UNIQUE → CASCADE, musician_id → CASCADE,
            is_locked DEFAULT 0, created_at, updated_at)

published_snapshots(id, confettura_id → CASCADE, kind['provisional'|'official'],
                    schema_version, snapshot_json, published_at)   -- immutabile

undo_states(id, confettura_id → CASCADE, action_type, state_json, created_at)
```

**Vincoli e note:** riferimenti sempre nella stessa Confettura (verificato dal servizio); posizione brani riordinabile (rinumerazione in una transazione, senza vincolo di unicità); snapshot mai modificati; assegnazione bloccata mai toccata dall'algoritmo.
**Derivati, non salvati** (calcolati ad ogni lettura): stato dei brani, carichi, medie, criticità, slot da decidere, liste extra. Motivo: evitare dati stale.
**Rimossi rispetto al PRD v1:** `extra_suggestions`, `assignments.is_extra`, `assignments.is_manual`, `imports.*_csv_path`, `confetture.is_preparation_active`, `applications.raw_comment` (sostituito da `application_comments`).

## 19. API

Le API sono separate dall'interfaccia. Tutto sotto `/api`; solo `/api/public/*` è senza login. Documentazione OpenAPI/Swagger attiva (`ENABLE_DOCS`). Il frontend usa **tipi TypeScript generati** dallo schema OpenAPI.

```
POST /api/auth/login            POST /api/auth/logout          GET /api/auth/me
GET  /api/health

GET/POST /api/confetture        GET/PATCH/DELETE /api/confetture/{id}
GET  /api/confetture/{id}/workspace      ← stato completo + derivati (fonte unica per la UI)

POST /api/confetture/{id}/form/structure            (upload JSON di struttura)
POST /api/confetture/{id}/structure/manual-song     (creazione manuale)
GET/PATCH /api/confetture/{id}/families
POST /api/confetture/{id}/csv/preview | validate | import
PATCH /api/confetture/{id}/csv/working              (correzione testi)
POST /api/confetture/{id}/csv/reset                 (ripristina importazione)

PATCH /api/songs/{id}      POST /api/songs/{id}/slots      PATCH/DELETE /api/slots/{id}
PATCH /api/musicians/{id}  POST/DELETE /api/applications   PUT/DELETE /api/preferences

POST /api/assignments (assegna)   POST /api/assignments/swap   POST /api/assignments/move
DELETE /api/assignments/{id}      POST /api/assignments/{id}/lock | unlock
POST /api/confetture/{id}/songs/reorder
POST /api/confetture/{id}/lock-complete-songs

POST /api/confetture/{id}/algorithm/run
POST /api/confetture/{id}/algorithm/resolve-ties    (opt-in)
POST /api/confetture/{id}/undo
POST /api/confetture/{id}/publish           GET /api/confetture/{id}/snapshots
GET  /api/snapshots/{id}/pdf?musician=      GET /api/confetture/{id}/export/json
POST /api/confetture/import/json

GET  /api/public/confetture        GET /api/public/confetture/{id}
GET  /api/public/confetture/{id}/pdf?musician=
```

Errori: JSON `{ "code": "...", "message": "...", "details": {...} }` con codici HTTP coerenti (400 validazione, 401, 404, 409 conflitto/vincolo).

## 20. Sicurezza, privacy, requisiti non funzionali

- **SEC-1** Password con Argon2; sessione con cookie `HttpOnly`, `SameSite=Lax`, firmato con `SECRET_KEY`; nessuna scadenza breve (sessione lunga).
- **SEC-2** Segreti solo in `.env` (fuori da Git); `.env.example` versionato. Nessuna credenziale Google nell'app (grazie a IMP-1).
- **SEC-3** Registro accessi (login riusciti/falliti, logout, IP). Nessun registro delle modifiche.
- **SEC-4** Tutte le API tranne `/api/public/*` richiedono login, **anche in locale**.
- **SEC-5** In locale l'app ascolta solo su `127.0.0.1`. Se resa raggiungibile da Internet: HTTPS obbligatorio, limite ai tentativi di login, `APP_MODE=public` per l'area pubblica (nessuna rotta admin registrata).
- **SEC-6** I dati sono conservati a tempo indeterminato salvo cancellazione manuale. Correzione/rimozione di un musicista = intervento manuale, con rigenerazione dello snapshot.
- **SEC-7** Repository privato prima dell'uso con dati reali; nessun dato reale nelle fixture.
- **NFR-1** Dimensioni di riferimento: ~40 musicisti, ≤ 100 brani (con eccezioni), migliaia di candidature al massimo. Esecuzione dell'algoritmo < 3 s; generazione PDF < 10 s; apertura workspace < 2 s.
- **NFR-2** Un solo processo Uvicorn, un solo admin: nessuna gestione della concorrenza.
- **NFR-3** L'area admin funziona **senza Internet** dopo l'importazione (nessun CDN a runtime: font e CSS inclusi nel build).
- **NFR-4** Installazione per un utente non tecnico: "installa Docker Desktop, doppio clic su `start.bat`".

## 21. Test e criteri di accettazione

### 21.1 Test obbligatori

Regressione CSV (virgole, campi quotati, celle vuote, Unicode, testo corrotto, strumenti multipli nella cella, musicisti/candidature duplicati, brano o strumento non in struttura, nomi lasciati com'erano, Voce + altro, più non vocali) · ricalcolo con blocchi · snapshot non modificato dalla bozza · export/import JSON.
**Raccomandato (basso costo, alto valore):** test automatici pytest per i casi dell'algoritmo in `01-algoritmo.md` §8 e per i criteri qui sotto. Li scrive l'AI; tu leggi i Given/When/Then.

### 21.2 Criteri di accettazione (Given / When / Then)

**A1 — Struttura.** Dato un JSON di struttura con domande checkbox, quando l'admin seleziona quelle che sono brani, allora si crea un brano per domanda e uno slot per opzione, inclusi gli strumenti senza voti.
**A2 — Campo quotato.** Dato un CSV con un campo quotato contenente virgole, quando viene analizzato, allora è un solo valore.
**A3 — Selezione multipla.** Dato il valore `Voce, Chitarra ritmica` e le opzioni note `Voce`, `Chitarra ritmica`, quando viene interpretato, allora produce due candidature; un testo non riconosciuto diventa commento, non errore.
**A4 — Errore bloccante.** Dato un CSV con uno strumento non presente nella struttura, quando l'admin valida, allora nessuna riga viene importata e si mostra strumento e riga.
**A5 — Secondo CSV.** Data una Confettura con CSV attivo, quando si tenta di importarne un altro, allora l'operazione è rifiutata finché non si esegue "Ripristina importazione".
**A6 — Candidato unico.** Dato uno slot con un solo candidato, quando gira l'algoritmo, allora è assegnato (anche con affidabilità 0).
**A7 — Bilanciamento.** Dati due candidati, A con 0 brani e affidabilità 7, B con 3 brani e affidabilità 9,5, e nessuna regola precedente che li distingua, allora vince A.
**A8 — Pareggio.** Dati due candidati equivalenti su tutte le regole, quando gira l'algoritmo (e "Risolvi pareggi" non è stato usato), allora lo slot è *da decidere* con entrambi elencati e nessuno assegnato.
**A9 — Blocco.** Data un'assegnazione bloccata, quando l'algoritmo gira di nuovo o si trascina un altro musicista sullo slot, allora resta invariata.
**A10 — Doppio ruolo vocale.** Dato un musicista assegnato a Voce e Chitarra nello stesso brano, allora carico = 1 brano, slot occupati = 2, e il PDF lo mostra due volte.
**A11 — Doppio ruolo non vocale.** Dato un candidato a due slot non vocali dello stesso brano, l'algoritmo ne assegna al più uno e segnala; il drag manuale del secondo mostra un avviso.
**A12 — Garanzia di partecipazione.** Dato un musicista con candidature e nessun brano al termine dell'algoritmo (a causa di blocchi, preferenze admin, doppio ruolo o pareggi), allora è evidenziato come criticità rossa con l'elenco degli slot a cui si è candidato e dei rispettivi assegnatari (bloccati o no). L'algoritmo non modifica assegnazioni bloccate né sceglie al posto dell'admin. Nei casi ordinari (nessun blocco/preferenza) le chiavi K2/K3/K5 di `01` fanno sì che ottenga almeno un brano (vedi test T10).
**A13 — Brano nascosto.** Dato un brano nascosto, allora non è elaborato, non conta nel carico e non compare in snapshot/PDF; mostrandolo di nuovo riappare con candidature e assegnazioni intatte.
**A14 — Snapshot.** Dato uno snapshot pubblicato, quando la bozza cambia, allora lo snapshot e il suo PDF non cambiano fino a una nuova pubblicazione.
**A15 — PDF provvisorio.** Dato uno snapshot provvisorio, il PDF riporta "Provvisoria" e distingue slot `tentative` e `open`.
**A16 — Undo.** Dopo un'esecuzione dell'algoritmo, "Annulla" ripristina esattamente lo stato precedente, blocchi compresi.
**A17 — Backup.** Data una Confettura esportata, quando il JSON è importato in un database vuoto, allora tutto (struttura, musicisti, candidature, commenti, preferenze, assegnazioni, blocchi, ordine, note, snapshot, CSV) è ripristinato; se il nome esiste, l'admin deve scegliere un altro nome.
**A18 — Accesso.** Dato un utente non autenticato, ogni endpoint non `/api/public/*` risponde 401.
**A19 — Cascata.** Cancellando una Confettura non restano righe orfane in nessuna tabella.
**A20 — Intestazione corrotta.** Data una colonna-brano con intestazione `SÃ¬, si puÃ²`, quando l'admin apre il mapping, allora il sistema propone `Sì, si può` e l'associazione avviene solo dopo conferma esplicita.
**A21 — Colonna commenti generali.** Data l'ultima colonna del CSV marcata come *commento generale*, quando l'importazione è approvata, allora il suo testo compare come nota nel profilo del musicista e **nessun brano fittizio** viene creato per quella colonna.
**A22 — Opzione con virgola interna.** Data l'opzione nota `Chitarra Arpeggio, Chitarra 2 (opzionale)` per un brano e una cella con esattamente quel testo, quando viene interpretata, allora produce **una sola** candidatura (non due), e lo slot risultante è proposto come facoltativo.

## 22. Roadmap

Vedi `03-guida-passo-passo.md`. In sintesi: 0 Ambiente → 1 Scheletro (con smoke test Docker) → 2 Dominio e DB → 3 Import → 4 Algoritmo (test-first) → 5 Workspace/DnD → 6 Snapshot, PDF, JSON → 7 Rifinitura e Docker di produzione → 8 Deploy → 9 Area pubblica (post-MVP).

## 23. Decisioni consolidate

Un solo admin · musicisti senza account · Confetture indipendenti, nessun catalogo · affidabilità manuale per Confettura · candidatura senza peso, già accettata · proposte extra confermate fuori dal sistema · completamento dei brani prima del bilanciamento, bilanciamento prima dell'affidabilità · nessuna casualità · pareggi all'admin · assegnazioni bloccabili · PDF dallo snapshot · snapshot statici · struttura modificabile dopo l'import, nessuna sincronizzazione col Form · backup JSON completo · admin offline dopo l'import · SQLite con schema compatibile con PostgreSQL · **frontend React + shadcn/ui** · **import struttura via Apps Script (JSON)** · **sviluppo nativo su Windows, esecuzione/deploy in Docker**.

## 24. Decisioni aperte (da confermare — default già applicato)

Elenco completo con motivazioni in `00-valutazione-prd-v1.md` §4. Le più importanti: D-03 (pareggi), D-04 (ordine delle chiavi di bilanciamento), D-07 (confermato/completo ≠ bloccato — sono due concetti indipendenti; come mostrare i `tentative` nello snapshot), D-08 (assegnazione manuale non bloccata di default), D-06 (organizzatore).
