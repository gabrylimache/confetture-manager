# Valutazione del PRD v1 e registro delle decisioni

Base di confronto: `PRD.md` (v1.0) e `risposte.md`.

## 1. Giudizio complessivo

**Il PRD v1 è solido sul dominio** (candidature, slot, snapshot, blocchi, Human-in-the-Loop) e recepisce bene la maggior parte delle tue risposte. Come base di conoscenza è una delle migliori che si possano avere prima di iniziare.

**Non era però ancora pronto per essere dato a un'AI che scrive codice**, perché:

1. l'algoritmo — il cuore del progetto — era descritto a parole, senza formula né casi di prova, e così com'era avrebbe prodotto decine di "conflitti" al primo lancio;
2. c'erano alcune incoerenze tra PRD, tabelle e risposte;
3. lo stack (Jinja2 + JS vanilla) non è compatibile con shadcn/ui, che ora vuoi usare;
4. mancavano alcune definizioni (slot vocale, stati della scaletta pubblicata, organizzatore, nomi abbreviati) senza cui il codice non si può scrivere;
5. un'assunzione tecnica era sbagliata: **le opzioni checkbox di Google Forms non hanno ID stabili**.

Nel v2 ho corretto tutto questo. Voto indicativo: **v1 = 7/10 come PRD di prodotto, 5/10 come specifica implementabile; v2 ≈ 9/10 dopo la conferma delle decisioni aperte.**

## 2. Cosa funzionava (mantenuto)

Separazione scaletta di lavoro / snapshot · candidatura senza peso · carico = brani distinti · voce + strumento = 1 brano · blocco delle assegnazioni · nessuna casualità · proposte extra come lista, non come assegnazione · struttura interna dopo l'import (nessuna sync col Form) · affidabilità manuale per Confettura · backup JSON · terminologia "Confettura" · errori CSV bloccanti con riga/colonna · un solo CSV per Confettura · portabilità verso PostgreSQL.

## 3. Problemi trovati e come sono stati risolti

### 3.1 Bloccanti (senza correzione il progetto si blocca o si comporta male)

| # | Problema | Correzione nel v2 |
|---|---|---|
| P1 | **Regole di parità + "niente scelte nascoste" ⇒ conflitti di massa.** All'inizio tutti hanno carico 0 e affidabilità 5: quasi ogni slot conteso sarebbe un pareggio. È il problema che oggi ti fa "fare la maggior parte del lavoro a mano". | Rinvio dei pareggi (si sciolgono man mano che i carichi cambiano) + chiavi aggiuntive K2/K5 + funzione **opt-in** "Risolvi pareggi rimasti" (`01` §3–§5). |
| P2 | **Formula del bilanciamento assente.** "Bilanciare", "comparabili", "media strumentale" non erano calcolabili. | Definizioni precise di `load`, `apps`, `fill`, `FLOOR`, medie famiglia, sotto-media, critici (`01` §2, §7). |
| P3 | **Opzioni Google Forms senza ID.** Il PRD prevedeva `external_option_id` per evitare "collegamenti fragili": non esiste. Le domande hanno un ID, le opzioni no (solo testo). Inoltre il CSV contiene solo intestazioni testuali. | Legame via ID item + testo opzione al momento dell'import, mapping esplicito salvato, poi solo ID interni (IMP-2/3/14). |
| P4 | **Slot vocale non definito.** La regola "Voce/Cori + altro" e "manca un solo strumento non vocale" richiedono di sapere quali slot sono vocali, ma "non serve distinguere gli strumenti nel codice". | Campi `family` e `is_vocal` per slot, **proposti** con parole chiave e **confermati dall'admin** in una tabella (IMP-7). |
| P5 | **Come si costruisce l'insieme degli slot da un CSV con celle multiple.** Dividere su `, ` è ambiguo se un'opzione contiene virgole, e il testo "Altro" finisce nella stessa cella. | Match con le opzioni note (più lunga prima); residuo = commento (IMP-11). |
| P6 | **Undo, algoritmo e drag-and-drop non definiti insieme.** Cosa annulla "Annulla" dopo un rilancio? | Undo con snapshot dello stato di lavoro, copre anche algoritmo e "Risolvi pareggi" (UI-6). |

### 3.2 Incoerenze PRD ↔ risposte / interne

| # | v1 | Risposte / logica | v2 |
|---|---|---|---|
| I1 | tabella `extra_suggestions` con ranking salvato | le extra sono liste ricalcolate; l'informazione "extra" si perde dopo la conferma | niente tabella; calcolo alla lettura; la nota admin sta sullo slot |
| I2 | `assignments.is_extra`, `is_manual` | "perde l'informazione", "non serve distinguere manuale/automatico" | rimossi |
| I3 | commento/tonalità su `applications` (per slot) | proprietà della candidatura nel Form ("Altro" è per brano) | `application_comments(musician, song)` |
| I4 | preferenza admin su candidato-**slot** | "al brano" | `admin_preferences(musician, song)` |
| I5 | "un assegnatario principale, altri su richiesta" | "se servono due strumenti uguali si distinguono nel form" | **1 slot = 1 assegnatario**, unico; due persone ⇒ secondo slot |
| I6 | CSV come file su disco (`*_path`) | "come file csv nel db" | testo nel DB (+ hash); semplifica backup e Docker |
| I7 | `is_preparation_active` + `is_public_current` | "solo is_attiva" / "attiva ≠ in preparazione" | un solo flag `is_public_current` |
| I8 | PDF include pending; filtro pubblico solo confermate | contraddittorio | stati `confirmed / tentative / open` nello snapshot, resi diversamente (PUB-3/6) |
| I9 | nome abbreviato "G. Limache" ma il DB ha solo `full_name` | nome e cognome in una cella unica | regola "iniziale primo token + resto" + campo `short_name` per i casi ambigui |
| I10 | "organizzatore non conta come musicista" mai recepito | risposta esplicita | flag `is_organizer` (DOM-5) |
| I11 | limiti personali: "sì, previsto" e "nessuno ha un limite" | contraddittorio | soglia **opzionale, solo avviso** (REL-4), nascosta se non impostata |
| I12 | ordine priorità: preferenza admin quinta, dopo la garanzia | risposte: preferenza subito dopo il completamento | K1 = preferenza, ma la garanzia è verificata in fase 3 e segnalata (ALG-9) |
| I13 | "Master List" usata ma mai definita | — | eliminata: "struttura del Form" |
| I14 | testo "Miglioramenti applicati" alla fine del PRD | meta-testo di una sessione precedente | rimosso |
| I15 | "test unitari dell'algoritmo: no" ma PRD chiede regressione CSV e ha già 19 criteri di accettazione | — | test **raccomandati** sull'algoritmo (`01` §8): l'AI li scrive, tu li leggi |

### 3.3 Lacune (mancava, ora c'è)

Definizione di brano *quasi completo* configurabile senza "regole custom" (basta rendere facoltativo uno slot) · flusso di **gestione errori import** con esempi · stati degli slot in snapshot · criteri di accettazione per doppio ruolo non vocale, brano nascosto, import JSON con nome già usato, Undo, autenticazione, cascata · pragma `foreign_keys` di SQLite · requisiti non funzionali (dimensioni, tempi) · modalità di **pubblicazione locale → remoto** resa esplicita (`APP_MODE`) e rimandata a post-MVP · errori API uniformi · ID dei requisiti per citarli nei prompt.

### 3.4 Rischi principali (e mitigazione)

| Rischio | Mitigazione |
|---|---|
| L'AI riscrive/altera le regole dell'algoritmo "per migliorarle" | `01` normativo + test T1–T14 + regola in `AGENTS.md` |
| Troppo scope insieme | Roadmap a fasi con criteri di fine fase; area pubblica fuori MVP |
| Dati reali di persone (e-mail) nel repository | `.gitignore`, repo privato, fixture solo sintetiche |
| Complessità di Docker su Windows | sviluppo nativo, Docker per l'esecuzione (`02` §4) |
| Perdita del database SQLite | backup CLI + backup pre-migrazione + export JSON |

## 4. Registro delle decisioni — **tutte confermate**

Confermate integralmente. Restano solo due chiarimenti che hai dato insieme alla conferma:

- **D-07** — la tua conferma precisa che "confermata" (riferito a un **brano**) significa solo che **tutti gli strumenti sono assegnati**, e quegli assegnatari **restano riassegnabili**. Non è quindi sinonimo di "bloccata". Questo era già vero per MUS-6 ("brano completo") nel v2, ma il termine "confermata" nel glossario e nello snapshot (PUB-3) lasciava intendere il contrario: **corretto** — vedi PRD §4 (glossario aggiornato) e PUB-3 (stato per-slot rinominato `locked` invece di `confirmed`, per non confondere il livello brano con il livello slot).
- Le fixture `*.realistic.*` e le sezioni IMP-11/12/17/18 del PRD sono state aggiornate con quanto emerso dal tuo CSV reale (vedi §6).

Tabella per riferimento (default = scelta applicata):

| ID | Decisione (default) | Alternativa | Impatto |
|---|---|---|---|
| D-01 | Import struttura via **Apps Script → JSON caricato**. Niente OAuth. | Forms API con OAuth (più fragile, credenziali da gestire) | alto sulla semplicità |
| D-02 | Frontend **React + Vite + TypeScript + Tailwind + shadcn/ui**; backend FastAPI. | Jinja2 + vanilla (incompatibile con shadcn) | alto |
| **D-03** | Pareggi: **rinviati**, poi lasciati all'admin; pulsante **opt-in** "Risolvi pareggi rimasti" (ordine alfabetico, annullabile). | Mai risolvere in automatico | alto sull'effort manuale |
| **D-04** | Chiavi: preferenza → sotto-soglia FLOOR=3 → **numero brani** → percentuale → meno alternative → affidabilità. | Percentuale prima del numero; FLOOR diverso | medio-alto |
| D-05 | Fascia di affidabilità per le extra = valore arrotondato. | Intervalli di 2 punti | basso |
| **D-06** | Organizzatore: escluso da medie/criticità/garanzia, ma assegnabile. | Escluso anche dalle assegnazioni automatiche | medio |
| **D-07** | "Confermato/completo" (brano) e "bloccato" (slot) sono **concetti indipendenti** — confermato dall'utente. Snapshot per-slot con `locked / tentative / open`; `tentative` in corsivo + asterisco nel PDF. | — (chiarito, non più un'alternativa aperta) | medio (aspetto del PDF) |
| **D-08** | Assegnazione manuale **non** bloccata di default; pulsante "blocca tutte le assegnazioni dei brani completi". | Assegnazione manuale = bloccata | medio (rischio di perdere lavoro al rilancio) |
| D-09 | Brani nascosti: ignorati dall'algoritmo e dal carico. | Contano nel carico | basso |
| D-10 | 1 slot = 1 assegnatario. | slot con quantità | basso (semplifica molto) |
| D-11 | `almost_rule`: `auto` (default) o `strict` per brano; casi speciali = slot facoltativo. | Regole custom per brano | basso |
| D-12 | Soglia personale: opzionale, solo avviso. | Eliminarla dall'MVP | basso |
| D-13 | Undo: ultimi 20 stati (basta 1 per il requisito). | Solo 1 | basso |
| D-14 | Sviluppo **nativo** su Windows; **Docker** per esecuzione e deploy; smoke test Docker a fine Fase 1. | Tutto in Docker dall'inizio | medio sulla velocità di sviluppo |
| D-15 | Preferenza admin per **brano** (come da tue risposte). | Per slot | basso |
| D-16 | L'ID stabile del brano è l'ID item di Google; dell'opzione, il testo. | — | informativo |

## 5. Domande ancora aperte (nessuna bloccante)

Tutte le domande della v2.0 sono state risolte dal CSV reale che hai condiviso (§6). L'unica ancora aperta:

1. Dove pubblicherai il sito pubblico (post-MVP)? Non serve deciderlo ora.

## 6. Cosa ha rivelato il CSV reale (nuovo, rispetto al v2.0)

Hai condiviso un pezzo troncato del CSV vero esportato da Google Sheets. Analizzato riga per riga, conferma l'approccio generale ma mostra 6 dettagli che la v2.0 non copriva ancora, ora corretti nel PRD:

| # | Osservazione nel CSV reale | Rischio se ignorato | Correzione |
|---|---|---|---|
| R1 | L'ordine delle colonne è `timestamp, email, "che strumenti suoni" (testo libero), Nome e Cognome, <brani…>, <commento finale>` — **gli strumenti dichiarati precedono il nome** | Un mapping che assume "nome poi strumenti" salta una colonna o la scambia | Mapping per **ruolo esplicito** scelto dall'admin per ogni colonna, ordine libero (IMP §8.1 punto 5) |
| R2 | L'ultima colonna del Form (`Dubbi o commenti? Scrivete pure qua`) è un **commento generale**, non un brano | Verrebbe creato un "brano" fittizio con quel titolo | Ruolo di mapping dedicato "commento generale" → `musicians.admin_notes` (IMP-17, A21) |
| R3 | Intestazioni di 4 brani **corrotte** da doppia codifica (`SÃ¬, si puÃ²`, `CuccurucucÃ¹`, `dignitÃ `, `PassÃ ' Nu Guaio`) — verificato: sono perfettamente ricostruibili ri-decodificando (UTF-8 letto come cp1252) | Brani non riconosciuti, o creati due volte con nomi diversi | Riparazione **proposta** nel mapping, confermata dall'admin (IMP-12, A20) |
| R4 | Un'opzione contiene una virgola: `Chitarra Arpeggio, Chitarra 2 (opzionale)` è **una sola** opzione del brano "Iris" | Lo split ingenuo su `, ` la spezza in due candidature inesistenti | Match sulle opzioni note **di quel brano**, non split cieco (già in IMP-11 dal v2.0; A22 nuovo test) |
| R5 | Lo stesso ruolo ha nomi leggermente diversi da un brano all'altro: `Chitarra 2`, `Chitarra 2 (Solo)`, `Chitarra 2/solo`, `Chitarra Principale/Solo`, `Chitarra Ritmica Acustica` | Tentazione di creare un "catalogo strumenti" globale e normalizzare | **Confermato che non serve**: ogni brano ha le proprie opzioni testuali indipendenti (DOM-6, IMP-11) |
| R6 | Spazi superflui in nomi e celle: `"persona cinque "`, `"Chitarra elettrica "`, `"Voce, Se possibile un semitono sotto "` | Musicisti duplicati per uno spazio, match delle opzioni che fallisce | Trim sistematico di nome e celle prima di ogni confronto (IMP-18) |

Nessuna di queste richiede di cambiare l'algoritmo o il modello dati: sono tutte nel **parser CSV e nel wizard di mapping** (`services/csv_import/`), che era già previsto come modulo a parte. Le fixture `fixtures/responses.realistic.csv` e `form-structure.realistic.json` replicano queste 6 situazioni; `responses.broken-truncated.csv` aggiunge un caso di riga tronca (campo tra virgolette non chiuso) per il test dell'errore bloccante "riga non interpretabile".
