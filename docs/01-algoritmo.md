# Algoritmo di assegnazione — specifica normativa

Documento normativo per PRD §10. Se il PRD e questo file divergono, **vale questo file** (e va corretto il PRD).

Punti segnati **[PROPOSTA]** non erano nelle tue risposte: sono scelte mie, con default già applicato, da confermare (vedi `00-valutazione-prd-v1.md` §4).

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
| `rel(m)` | affidabilità 0–10 |
| `alt(m, g)` | numero di **altri** brani (≠ `g`) in cui `m` ha una candidatura su uno slot **ancora non assegnato** |
| `eligible(m, s)` | `m` è candidato di `s`, `s` non è assegnato, e (se `s` è non vocale) `m` non ha già uno slot **non vocale** nello stesso brano |

**Regola del doppio ruolo:** un musicista può avere **al massimo uno slot non vocale** per brano e **qualsiasi numero di slot vocali**.

## 3. Chiavi di confronto tra candidati

Per lo slot `s` del brano `g`, i candidati eleggibili sono confrontati con questa sequenza di chiavi, **nell'ordine** (la prima che distingue decide):

| # | Chiave | Direzione | Origine |
|---|---|---|---|
| K1 | `pref(m, g)` | vero prima | tua priorità 2 (solo admin) |
| K2 | `below_floor(m)` | vero prima | evitare "una o due assegnazioni" **[PROPOSTA]** |
| K3 | `load(m)` | minore prima | tua priorità 3 |
| K4 | `fill(m)` | minore prima | "percentuale confermate/proposte" |
| K5 | `alt(m, g)` | minore prima | garanzia di partecipazione **[PROPOSTA]** |
| K6 | `rel(m)` | maggiore prima | tua priorità 4 |

Se dopo K6 due o più candidati sono identici → **pareggio (TIE)**: nessuno viene scelto.

**Perché K2, K3, K4 come sono.** Confrontiamo candidati *dello stesso slot*, quindi già della stessa famiglia (o polistrumentisti che vi partecipano): usare il `load` totale grezzo realizza "comparata con gli altri dello strumento" e la regola dei polistrumentisti (chi ha 7 brani come cantante non è favorito su uno slot chitarra). La normalizzazione per famiglia serve alle **analytics** e alle **proposte extra**, non a questa scelta.
**K2** evita che chi ha poche candidature resti a 1–2 brani mentre altri ne hanno 6. **K5** evita lo "starvation": se A (5 candidature) e B (1 sola) sono pari su tutto, B passa prima, perché A ha altre strade.
**K6** ultima, come da tue risposte ("per lo spareggio si guarda principalmente la parità").

> **Domanda D-04:** K3 (numero di brani) prima di K4 (percentuale)? Ho scelto il numero perché è nella tua lista ufficiale di priorità. Se invece per te la percentuale "confermate/proposte" deve prevalere, basta scambiare K3 e K4.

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
        best = top_by_keys(cands, K1..K6)          # tutti i candidati a pari chiavi al primo posto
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

Nella pratica K2/K3/K5 fanno già sì che la garanzia sia quasi sempre rispettata; restano criticità solo per blocchi, preferenze admin, doppio ruolo forzato o pareggi.

### Fase 4 — Risultato
L'algoritmo restituisce (senza accedere al database):
```
AlgorithmResult {
  assignments:      [(slot_id, musician_id)],          # proposte non bloccate
  slots_to_decide:  [{slot_id, kind: TIE|DOUBLE_ROLE, candidates:[musician_id]}],
  critical:         [{musician_id, kind: NO_SONGS, options:[…]}],
  changed_count:    int                                # rispetto allo stato precedente
}
```
Il servizio applicativo: salva lo stato di undo, sostituisce le assegnazioni non bloccate, restituisce il riepilogo. Lo stato "slot da decidere" e le liste extra si **ricalcolano alla lettura**, non si salvano.

## 5. Funzione opt-in: "Risolvi pareggi rimasti" [PROPOSTA — D-03]

**Il problema:** con regole strette "pareggio ⇒ decide l'admin", una prima esecuzione può lasciare molti pareggi *perfettamente simmetrici* (due persone identiche per carico, rapporto, alternative, affidabilità). Chiedere all'admin di decidere decine di volte annullerebbe il vantaggio dell'automazione, ed è esattamente il lavoro manuale che oggi vuoi eliminare.

**La soluzione, senza violare ALG-2:** un pulsante **separato ed esplicito**, mai eseguito da solo. Dopo che l'admin lo preme:
1. si prende il primo slot in pareggio in ordine di elaborazione;
2. si sceglie tra i pari **in ordine alfabetico del nome completo** (`casefold`, poi stringa esatta);
3. si riesegue la Fase 2 (i carichi sono cambiati, altri pareggi si sciolgono);
4. si ripete finché non restano pareggi.

Le assegnazioni così create sono **normali, non bloccate**, elencate in un riepilogo ("N pareggi risolti per ordine alfabetico"), e **annullabili** con Undo. Il default dell'app resta *non* risolvere. Se preferisci tenerti tutto manuale, si elimina la funzione senza toccare il resto.

## 6. Proposte extra (slot senza candidati)

Per uno slot `s` (famiglia `F`, brano `g`) senza candidati:

1. **Idonei:** musicisti con ≥ 1 candidatura su uno slot della famiglia `F` in *un altro* brano; che non hanno già uno slot non vocale in `g` (se `s` è non vocale); non già assegnati a `s`.
2. **Ordine:** `band = round(rel)` (più alta prima) → `load(m) − avg_load(F)` (più basso prima). I **pari merito restano affiancati**, nessuna scelta nascosta. **[PROPOSTA — D-05]**: la "fascia di affidabilità" è il valore arrotondato all'intero.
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

Notazione: `A`, `B`, `C` musicisti; `S1…` brani; tra parentesi `[rel]` = affidabilità (default 5). "Carico" = brani distinti assegnati. Tutti i casi partono da zero assegnazioni salvo dove indicato. Ognuno diventa un test pytest (`backend/tests/test_algorithm.py`).

| # | Situazione | Risultato atteso |
|---|---|---|
| **T1** | S1 Voce: candidati `{A}` | A assegnato (anche con `rel = 0`) |
| **T2** | S1 Basso: `{A[7], B[9.5]}`. B ha già 3 assegnazioni **bloccate** in S2, S3, S4 (uniche candidature di B oltre S1). A ha solo S1. | **A** (K2/K3: carico 0 < 3, l'affidabilità non conta) |
| **T3** | S1 Basso: `{A, B}`, entrambi `apps=1`, `load=0`, `rel=5` | **TIE**: slot da decidere con `{A,B}`; nessuno assegnato |
| **T3b** | Come T3, più S2 Basso: `{A}` | S2→A (Fase 1). Poi S1: A ha carico 1, B 0 → **B**. Nessun pareggio |
| **T3c** | Come T3 dopo "Risolvi pareggi rimasti" | S1→**A** (ordine alfabetico), riepilogo "1 pareggio risolto" |
| **T4** | S1 Basso: B **bloccato**; A migliore su tutte le chiavi | B resta. L'algoritmo non tocca lo slot |
| **T5** | S1: Voce `{A}`, Chitarra `{A}` | A su **entrambi**; carico(A) = 1; slot occupati = 2 |
| **T6** | S1: Chitarra `{A}`, Basso `{A}` (entrambi non vocali) | **DOUBLE_ROLE**: nessuno assegnato, entrambi slot da decidere, brano incompleto |
| **T6b** | S1: Chitarra `{A}`, Basso `{A, B}` | Chitarra→A (Fase 1), Basso→**B** (A non più eleggibile) |
| **T7** | S1 Basso: `{A, B}`; admin ha impostato `pref(B, S1)`; B carico 2, A carico 0 | **B** (K1 prima di tutto) |
| **T8** | S1 Basso: `{A[0]}` | A assegnato (affidabilità bassa non esclude il candidato unico) |
| **T9** | S1 nascosto; A candidato solo a S1 | S1 non elaborato; nessuna assegnazione; A **non** critico (nessuna candidatura su brani attivi) |
| **T10** | S1 Basso: `{A[7], B[5]}`, entrambi `load=0`, `fill=0`. A: 5 candidature (altre 4 slot ancora liberi); B: solo S1. | **B** (K5: meno alternative). Senza K5 avrebbe vinto A e B sarebbe rimasto a 0 |
| **T11** | Rilancio: A assegnato manualmente e non bloccato a S1; l'algoritmo dà S1 a B | Dopo rilancio S1→B (le assegnazioni non bloccate si ricostruiscono) |
| **T12** | Dopo un'esecuzione qualsiasi, `Undo` | Stato identico a quello prima dell'esecuzione (assegnazioni e blocchi) |
| **T13** | Stessi dati, due esecuzioni consecutive | Risultati **identici** (determinismo) |
| **T14** | A ha 0 brani e `apps ≥ 1`, tutti i suoi slot assegnati a bloccati altrui | A in **criticità NO_SONGS** con elenco slot e assegnatari; nessuna modifica automatica |

## 9. Implementazione (per chi scrive il codice)

- Modulo puro `backend/app/services/algorithm/` **senza import di SQLAlchemy/FastAPI**: riceve dataclass, restituisce dataclass. Testabile senza database.
- Un solo punto in cui vive la logica delle chiavi (`ranking.py`); la stessa funzione serve l'algoritmo, la lista "slot da decidere" e le proposte extra, per evitare incoerenze.
- Nessun `random`, nessun `set` iterato senza ordinamento esplicito (in Python l'ordine dei set non è garantito tra esecuzioni con stringhe: usare liste ordinate per `position`/chiave esplicita).
- Ogni funzione ha una docstring che cita l'ID del requisito (`ALG-3`, ecc.).
- Prima si scrivono i test T1–T14, poi il codice.

## 10. Possibili evoluzioni (non nell'MVP)

- Passo di **miglioramento locale**: scambi tra assegnazioni non bloccate che riducono la differenza di carico. Da valutare solo dopo aver visto risultati su dati reali.
- Solver di ottimizzazione (es. OR-Tools) se le regole diventassero vincoli rigidi (limiti massimi veri, orari).
