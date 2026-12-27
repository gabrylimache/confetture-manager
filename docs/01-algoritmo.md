# Algoritmo di assegnazione — specifica normativa

Documento normativo per PRD §10. Se il PRD e questo file divergono, **vale questo file** (e va corretto il PRD).

Punti segnati **[PROPOSTA]** non erano nelle tue risposte: sono scelte mie, con default già applicato, da confermare (vedi `00-valutazione-prd-v1.md` §4).

> **Revisione del 2026-12-26 (decisa con l'organizzazione).** L'**affidabilità** (`rel`, 0–10 data dall'admin) è stata **rimossa** perché soggettiva: il giudizio dell'admin resta esplicito e visibile tramite preferenza (K1) e blocco. Al suo posto entrano criteri oggettivi o dichiarati dal musicista: **massimo di brani** (K2), **«Ci tengo»** su al massimo 4 brani (K4), **rotazione** rispetto alla Confettura precedente (K8). I pareggi residui si sciolgono con un **sorteggio riproducibile** (§5) e ogni proposta porta il suo **motivo** in una riga (§4, Fase 4).

---

## 1. Cosa fa davvero l'algoritmo (osservazione che semplifica tutto)

Nel tuo sistema **non esistono limiti rigidi di brani, né orari, né conflitti tra persone**. Quindi un musicista può essere assegnato a *tutti* gli slot per cui si è candidato senza violare alcun vincolo. Ne segue che:

- **Un brano è completabile se ogni slot obbligatorio ha almeno un candidato.** Il "massimizzare i brani completi" non richiede un'ottimizzazione complessa: dipende dalla copertura delle candidature.
- L'unico caso in cui assegnare bene o male cambia il numero di brani completi è il **doppio ruolo non vocale** (un musicista candidato a Chitarra *e* Basso nello stesso brano può coprirne uno solo).
- Il vero lavoro dell'algoritmo è quindi **scegliere tra più candidati per lo stesso slot in modo equo**, e **segnalare** ciò che non può decidere.

Per questo l'algoritmo è un procedimento a fasi, deterministico e spiegabile, non un solver di ottimizzazione. Con ~40 musicisti e ≤100 brani esegue in millisecondi.

## 2. Definizioni

Considerando solo **brani attivi** (non nascosti):

| Simbolo | Definizione |
|---|---|
| `load(m)` | numero di brani **distinti** in cui `m` ha ≥ 1 assegnazione (bloccata o no) |
| `apps(m)` | numero di brani distinti in cui `m` ha ≥ 1 candidatura |
| `fill(m)` | `load(m) / apps(m)` (0 se `apps = 0`) |
| `FLOOR` | parametro, default **3** |
| `below_floor(m)` | `load(m) < min(apps(m), FLOOR)` |
| `pref(m, g)` | l'admin ha impostato una preferenza per `m` sul brano `g` |
| `fav(m, g)` | `m` ha segnato **«Ci tengo»** sul brano `g` nel form (al massimo 4 brani, solo su brani in cui ha scelto uno strumento; si può solo aggiungere) |
| `max(m)` | massimo di brani desiderato, dichiarato da `m` nel form (facoltativo, modificabile finché si vota) |
| `prev(m)` | brani distinti (non nascosti) assegnati a `m` nella **Confettura precedente** (data evento precedente, poi id). La persona si riconosce dall'utente collegato, altrimenti dal nome completo senza maiuscole; 0 se non c'era |
| `alt(m, g)` | numero di **altri** brani (≠ `g`) in cui `m` ha una candidatura su uno slot **ancora non assegnato** |
| `eligible(m, s)` | `m` è candidato di `s`, `s` non è assegnato, e (se `s` è non vocale) `m` non ha già uno slot **non vocale** nello stesso brano |

**Regola del doppio ruolo:** un musicista può avere **al massimo uno slot non vocale** per brano e **qualsiasi numero di slot vocali**.

## 3. Chiavi di confronto tra candidati

Per lo slot `s` del brano `g`, i candidati eleggibili sono confrontati con questa sequenza di chiavi, **nell'ordine** (la prima che distingue decide):

| # | Chiave | Direzione | Origine |
|---|---|---|---|
| K1 | `pref(m, g)` | vero prima | preferenza esplicita dell'admin |
| K2 | `max(m)` non raggiunto (`load(m) < max(m)`, oppure nessun massimo) | vero prima | dichiarato dal musicista |
| K3 | `below_floor(m)` | vero prima | evitare "una o due assegnazioni" **[PROPOSTA]** |
| K4 | `fav(m, g)` | vero prima | «Ci tengo» del musicista |
| K5 | `load(m)` | minore prima | priorità 3 |
| K6 | `fill(m)` | minore prima | "percentuale confermate/proposte" |
| K7 | `alt(m, g)` | minore prima | garanzia di partecipazione **[PROPOSTA]** |
| K8 | `prev(m)` | minore prima | rotazione tra Confetture |

Se dopo K8 due o più candidati sono identici → **pareggio (TIE)**: nessuno viene scelto.

**Perché K2 e K4 dove sono.** Chi ha raggiunto il proprio massimo passa dietro agli altri (K2) ma resta candidato: se è l'unico, viene comunque assegnato. «Ci tengo» (K4) viene **dopo** `below_floor` (K3): chi è rimasto quasi senza brani passa prima di chi ne ha già abbastanza, anche se quest'ultimo ci tiene.
**Perché K3, K5, K6 come sono.** Confrontiamo candidati *dello stesso slot*, quindi già della stessa famiglia (o polistrumentisti che vi partecipano): usare il `load` totale grezzo realizza "comparata con gli altri dello strumento" e la regola dei polistrumentisti (chi ha 7 brani come cantante non è favorito su uno slot chitarra). La normalizzazione per famiglia serve alle **analytics** e alle **proposte extra**, non a questa scelta.
**K2** evita che chi ha poche candidature resti a 1–2 brani mentre altri ne hanno 6. **K5** evita lo "starvation": se A (5 candidature) e B (1 sola) sono pari su tutto, B passa prima, perché A ha altre strade.
**K8** (rotazione) ultima: a parità di tutto passa chi nella Confettura precedente ha suonato meno, così chi perde uno spareggio oggi è favorito la volta dopo.

> **Domanda D-04:** K5 (numero di brani) prima di K6 (percentuale)? Ho scelto il numero perché è nella tua lista ufficiale di priorità. Se invece per te la percentuale "confermate/proposte" deve prevalere, basta scambiare K5 e K6.

## 4. Fasi

### Fase 0 — Preparazione
1. Carica solo i brani **attivi**.
2. **Rimuovi in memoria tutte le assegnazioni non bloccate.** Conserva quelle bloccate.
3. Calcola `load`, `apps`, ecc. partendo dalle sole assegnazioni bloccate.
4. Determina l'**ordine di elaborazione dei brani** (classe, poi posizione in scaletta):
   - **Classe 1:** ogni slot obbligatorio è coperto (bloccato) o ha ≥ 1 candidato;
   - **Classe 2:** manca un solo slot obbligatorio, non vocale;
   - **Classe 3:** mancano esattamente Basso e Batteria (famiglie);
   - **Classe 4:** tutti gli altri.
   Gli slot dentro un brano sono ordinati per `position`.

> L'ordine di elaborazione usa la **posizione in scaletta** (che decidi tu). Serve solo a rendere il risultato riproducibile; **non** viene mai usato per scegliere tra due candidati dello stesso slot.

### Fase 1 — Assegnazioni obbligate (candidato unico)
Ripeti finché non cambia nulla:
1. Trova tutti gli slot non assegnati con **un solo** candidato eleggibile.
2. Se lo stesso musicista è l'unico candidato di **≥ 2 slot non vocali dello stesso brano**, non assegnare nessuno di quegli slot: segnali **DOUBLE_ROLE** (slot da decidere).
3. Assegna gli altri. Aggiorna `load`, eleggibilità (assegnare `s1` a X toglie X dagli altri slot non vocali del brano).

Questa fase precede le scelte contese: garantisce che chi è *indispensabile* per uno slot non venga "speso" altrove nello stesso brano (è il solo punto in cui l'effetto sul completamento del brano conta).

### Fase 2 — Slot contesi, con rinvio dei pareggi
`pending` = slot non assegnati con ≥ 2 candidati eleggibili, in ordine di elaborazione.

```python
progress = True
while progress:
    progress = False
    for slot in pending_in_order():
        cands = eligible_candidates(slot)          # ricalcolati ogni volta
        if len(cands) == 0:  continue              # nessuno eleggibile: resta scoperto/da decidere
        if len(cands) == 1:  assign(slot, cands[0]); progress = True; continue
        best = top_by_keys(cands, K1..K8)          # tutti i candidati a pari chiavi al primo posto
        if len(best) == 1:
            assign(slot, best[0]); progress = True
        # altrimenti: RINVIA (resta in pending)
# quello che resta in pending con ≥2 candidati pari = pareggi veri
```

Il **rinvio** è la chiave: un pareggio iniziale (tutti a `load = 0`) spesso si scioglie dopo che altri slot sono stati assegnati e i carichi si sono differenziati. Ciò che resta dopo il punto fisso è un **pareggio vero** ed entra nella lista **slot da decidere (TIE)** con i candidati pari elencati.

### Fase 3 — Controllo della garanzia di partecipazione (solo segnalazione)
Per ogni musicista **non organizzatore** con `apps ≥ 1` e `load = 0` al termine:
- segnala una **criticità rossa** con l'elenco degli slot a cui si è candidato e chi li ha (con indicazione bloccato/no);
- **non modifica nulla** (ALG-9): scegliere tra "completare il brano" e "dare un brano a lui" spetta all'admin.

Nella pratica K3/K5/K7 fanno già sì che la garanzia sia quasi sempre rispettata; restano criticità solo per blocchi, preferenze admin, doppio ruolo forzato o pareggi.

### Fase 4 — Risultato
L'algoritmo restituisce (senza accedere al database):
```
AlgorithmResult {
  assignments:      [(slot_id, musician_id)],          # proposte non bloccate
  slots_to_decide:  [{slot_id, kind: TIE|DOUBLE_ROLE, candidates:[musician_id]}],
  critical:         [{musician_id, kind: NO_SONGS, options:[…]}],
  changed_count:    int,                               # rispetto allo stato precedente
  reasons:          {slot_id: "motivo in una riga"}    # per ogni proposta
}
```
Il **motivo** dice quale chiave ha separato il vincitore dal secondo, con i numeri che contano (es. "Meno brani assegnati: 1 contro 3.", "Ha segnato «Ci tengo» su questo brano.", "Unico candidato disponibile."). Si salva sull'assegnazione e si mostra all'admin con un'icona discreta; un'assegnazione manuale o spostata lo perde.
Il servizio applicativo: salva lo stato di undo, sostituisce le assegnazioni non bloccate, restituisce il riepilogo. Lo stato "slot da decidere" e le liste extra si **ricalcolano alla lettura**, non si salvano.

## 5. Funzione opt-in: "Sorteggia i pareggi" [D-03, rivista il 2026-12-26]

**Il problema:** con regole strette "pareggio ⇒ decide l'admin", una prima esecuzione può lasciare pareggi *perfettamente simmetrici*. Chiedere all'admin di decidere decine di volte annullerebbe il vantaggio dell'automazione.

**La soluzione, senza violare ALG-2:** un pulsante **separato ed esplicito** ("Sorteggia i pareggi" nel workspace, visibile solo se ci sono pareggi), mai eseguito da solo. Dopo che l'admin lo preme:
1. si prende il primo slot in pareggio in ordine di elaborazione;
2. si sceglie tra i pari con un **sorteggio riproducibile**: vince chi ha il valore più basso di `sha256("confettura-<id>|<slot_id>|<musician_id>")`. È casuale rispetto alle persone (nessun vantaggio dal nome, a differenza dell'ordine alfabetico usato prima) ma **identico** a parità di dati;
3. si riesegue la Fase 2 (i carichi sono cambiati, altri pareggi si sciolgono);
4. si ripete finché non restano pareggi.

Le assegnazioni così create sono **normali, non bloccate**, con motivo "Pareggio perfetto risolto con sorteggio.", elencate in un riepilogo ("N pareggi risolti con sorteggio") e **annullabili** con Undo. Il default dell'app resta *non* risolvere.

## 6. Proposte extra (slot senza candidati)

Per uno slot `s` (famiglia `F`, brano `g`) senza candidati:

1. **Idonei:** musicisti con ≥ 1 candidatura su uno slot della famiglia `F` in *un altro* brano; che non hanno già uno slot non vocale in `g` (se `s` è non vocale); non già assegnati a `s`.
2. **Ordine:** `load(m) − avg_load(F)` (più basso prima). I **pari merito restano affiancati**, nessuna scelta nascosta. (Fino al 2026-12-26 si ordinava prima per fascia di affidabilità: rimossa.)
3. **Avvisi:** badge se `load(m)` supera `avg_load(F)` o la soglia personale.
4. L'admin può sempre aggiungere manualmente un musicista fuori lista.
5. Non si assegna nulla in automatico. Nessuna scadenza né stati di rifiuto.

## 7. Analytics collegate

- `avg_load(F)` = media di `load(m)` dei musicisti (non organizzatori) con almeno una candidatura in famiglia `F`.
- **Sotto la media:** `load(m) < min` delle `avg_load` delle famiglie di `m`.
- **Critico (rosso):** `apps ≥ 1 e load = 0`, oppure `load < min(apps, FLOOR)`.
- **Carico alto (giallo):** `load > suggested_song_limit` se impostato, altrimenti `load > 1.5 × avg_load(famiglia principale) + 1`.
- Famiglia principale = quella con più candidature del musicista.

## 8. Casi di prova (golden tests)

Notazione: `A`, `B`, `C` musicisti; `S1…` brani. "Carico" = brani distinti assegnati. Tutti i casi partono da zero assegnazioni salvo dove indicato. Ognuno diventa un test pytest (`backend/tests/test_algorithm.py`).

| # | Situazione | Risultato atteso |
|---|---|---|
| **T1** | S1 Voce: candidati `{A}` | A assegnato |
| **T2** | S1 Basso: `{A, B}`. B ha già 3 assegnazioni **bloccate** in S2, S3, S4 (uniche candidature di B oltre S1). A ha solo S1. | **A** (K3/K5: carico 0 < 3) |
| **T3** | S1 Basso: `{A, B}`, entrambi `apps=1`, `load=0`, `prev=0` | **TIE**: slot da decidere con `{A,B}`; nessuno assegnato |
| **T3b** | Come T3, più S2 Basso: `{A}` | S2→A (Fase 1). Poi S1: A ha carico 1, B 0 → **B**. Nessun pareggio |
| **T3c** | Come T3 dopo "Sorteggia i pareggi" | S1→uno dei due per sorteggio, l'altro poi ha carico maggiore; "1 pareggio risolto"; stesso seme ⇒ stesso risultato |
| **T3d** | Stesso pareggio con semi diversi | Vincono persone diverse: nessun vantaggio dal nome |
| **T4** | S1 Basso: B **bloccato**; A migliore su tutte le chiavi | B resta. L'algoritmo non tocca lo slot |
| **T5** | S1: Voce `{A}`, Chitarra `{A}` | A su **entrambi**; carico(A) = 1; slot occupati = 2 |
| **T6** | S1: Chitarra `{A}`, Basso `{A}` (entrambi non vocali) | **DOUBLE_ROLE**: nessuno assegnato, entrambi slot da decidere, brano incompleto |
| **T6b** | S1: Chitarra `{A}`, Basso `{A, B}` | Chitarra→A (Fase 1), Basso→**B** (A non più eleggibile) |
| **T7** | S1 Basso: `{A, B}`; admin ha impostato `pref(B, S1)`; B carico 2, A carico 0 | **B** (K1 prima di tutto) |
| **T8** | S1 Basso: `{A}` con `max(A) = 0` | A assegnato (il massimo non esclude il candidato unico) |
| **T9** | S1 nascosto; A candidato solo a S1 | S1 non elaborato; nessuna assegnazione; A **non** critico (nessuna candidatura su brani attivi) |
| **T10** | S1 Basso: `{A, B}`, entrambi `load=0`, `fill=0`. A: 5 candidature (altre 4 slot ancora liberi); B: solo S1. | **B** (K7: meno alternative). Senza K7 B rischierebbe di restare a 0 |
| **T11** | Rilancio: A assegnato manualmente e non bloccato a S1; `prev(A)=2`, `prev(B)=0` | Dopo rilancio S1→B (le assegnazioni non bloccate si ricostruiscono; decide K8) |
| **T12** | Dopo un'esecuzione qualsiasi, `Undo` | Stato identico a quello prima dell'esecuzione (assegnazioni e blocchi) |
| **T13** | Stessi dati, due esecuzioni consecutive | Risultati **identici** (determinismo) |
| **T14** | A ha 0 brani e `apps ≥ 1`, tutti i suoi slot assegnati a bloccati altrui | A in **criticità NO_SONGS** con elenco slot e assegnatari; nessuna modifica automatica |
| **T15** | S1 Basso: `{A, B}` pari su tutto, `fav(B, S1)` | **B** (K4), motivo «Ci tengo» |
| **T16** | Come T15 ma B ha già 3 brani bloccati | **A** (K3 prima di K4) |
| **T17** | S1 Basso: `{A, B}`, `fav(A, S1)` ma `max(A) = 0` | **B** (K2 prima di K4) |
| **T18** | S1 Basso: `{A, B}` pari su tutto, `prev(A)=3`, `prev(B)=1` | **B** (K8), motivo con i due numeri |
| **T19** | Preferenza admin e candidato unico nello stesso brano | Motivi "Preferenza dell'admin…" e "Unico candidato disponibile." |

## 9. Implementazione (per chi scrive il codice)

- Modulo puro `backend/app/services/algorithm/` **senza import di SQLAlchemy/FastAPI**: riceve dataclass, restituisce dataclass. Testabile senza database.
- Un solo punto in cui vive la logica delle chiavi (`ranking.py`); la stessa funzione serve l'algoritmo, la lista "slot da decidere" e le proposte extra, per evitare incoerenze.
- Nessun `random`, nessun `set` iterato senza ordinamento esplicito (in Python l'ordine dei set non è garantito tra esecuzioni con stringhe: usare liste ordinate per `position`/chiave esplicita).
- Ogni funzione ha una docstring che cita l'ID del requisito (`ALG-3`, ecc.).
- Prima si scrivono i test T1–T14, poi il codice.

## 10. Possibili evoluzioni (non nell'MVP)

- Passo di **miglioramento locale**: scambi tra assegnazioni non bloccate che riducono la differenza di carico. Da valutare solo dopo aver visto risultati su dati reali.
- Solver di ottimizzazione (es. OR-Tools) se le regole diventassero vincoli rigidi (limiti massimi veri, orari).
