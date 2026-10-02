# Feature: aggiungere una canzone dopo l'import, modificare i titoli

Documento di continuazione sviluppo. Presuppone che l'import (struttura + CSV) sia già stato approvato per la Confettura e che Workspace, algoritmo e snapshot siano già funzionanti. Riferimenti agli ID del PRD (`docs/PRD_v2.md`) dove pertinente.

## 1. Perché serve

Dopo l'approvazione del CSV (PRD §8.6), capita di dover aggiungere un brano **non presente nel Google Form** (deciso dopo, proposto da un musicista, ecc.). Il PRD prevedeva già questo caso in parte:

- **IMP-6**: creazione manuale di brani e slot come alternativa all'import.
- **DOM-10**: *"L'admin può aggiungere/eliminare candidature, aggiungere slot, rinominare slot, cambiare famiglia/obbligatorietà, **in qualsiasi momento**."*
- Schema dati: `songs.source_item_id` è **nullable** proprio per i brani senza origine dal Form; `applications.source` vale `'csv'` **o `'admin'`**, quindi una candidatura creata a mano dall'admin è già un caso previsto, non un'eccezione.

Quello che manca è **l'esposizione nell'interfaccia**: oggi la creazione manuale vive solo nel wizard di import iniziale. Questa feature la rende disponibile anche a import già concluso, dal Workspace, e aggiunge la modifica del titolo per qualunque brano (non solo quelli nuovi).

## 2. Ambito della feature

| # | Cosa | Dove |
|---|---|---|
| FEAT-1 | Pulsante "+ Nuova canzone" nel Workspace | nuovo |
| FEAT-2 | Form di creazione: titolo (obbligatorio), tonalità e note pubbliche (opzionali) | nuovo |
| FEAT-3 | Dopo la creazione, editor degli slot per quel brano (stesso componente usato nel wizard import, §8.4 del PRD) | riuso |
| FEAT-4 | Candidatura manuale: associare un musicista esistente a uno slot, senza che sia passato dal CSV | nuovo (l'endpoint esiste già, manca l'interfaccia) |
| FEAT-5 | Modifica del titolo di **qualunque** brano (non solo quelli nuovi), inline nell'header | nuovo |

**Esplicitamente fuori ambito** (non richiesto, non implementarlo qui): creare un musicista nuovo che non esiste nella Confettura; eliminare un brano (esiste già "nascondi", DOM-10/MUS-10, sufficiente); riordinare la posizione al momento della creazione (si aggiunge in coda, poi si riordina con il drag-and-drop già esistente, UI-1).

## 3. Backend

### 3.1 Creazione del brano fuori dal wizard

Verifica per primo questo punto, perché determina se serve un endpoint nuovo o solo un aggiustamento:

> **Controlla se `POST /api/confetture/{id}/structure/manual-song` ha una condizione che lo blocca dopo che l'import è stato approvato** (es. un controllo su `imports.validated_at IS NOT NULL`, o uno stato "fase di import" lato frontend che nasconde il pulsante). Se c'è, **va rimossa**: questo endpoint deve restare disponibile per tutta la vita della Confettura, non solo durante l'import iniziale. Se l'endpoint non ha questa limitazione, va solo richiamato da un punto nuovo dell'interfaccia (§4).

Corpo della richiesta (se non già così): `{ "title": str, "tonality": str | null, "public_notes": str | null }`. Risposta: il brano creato, con `position` = ultima posizione della Confettura + 1, `source_item_id = null`, `is_hidden = false`, `is_admin_validated = false`.

Validazione: `title` non vuoto dopo trim (nessun vincolo di unicità sul titolo: due brani omonimi sono un caso raro ma non un errore).

### 3.2 Slot del nuovo brano

Nessun endpoint nuovo: `POST /api/songs/{id}/slots` esiste già (PRD §19). Verifica solo che la **proposta automatica famiglia/vocale/obbligatorietà per parole chiave** (IMP-7) sia richiamabile anche qui e non solo nel wizard — se quella logica è dentro un componente React legato al flusso di import, va estratta in una funzione condivisa, non duplicata.

### 3.3 Candidatura manuale

Nessun endpoint nuovo: `POST /api/applications` con `{ "musician_id": int, "instrument_slot_id": int }`, `source` impostato server-side a `'admin'`. Vincolo già esistente da rispettare: `UNIQUE(musician_id, instrument_slot_id)` — se il frontend tenta di aggiungere una candidatura già presente, il backend risponde 409 e il frontend mostra "già candidato/a", non un errore generico.

### 3.4 Modifica titolo

`PATCH /api/songs/{id}` esiste già per altri campi (note, tonalità, `almost_rule`, ecc. — PRD §19); verifica che accetti anche `title`. Se oggi `title` è escluso dallo schema di update, aggiungilo: stesso endpoint, stessa validazione (non vuoto dopo trim), nessun impatto su `position`, slot, candidature o assegnazioni.

**Importante:** modificare il titolo **non** deve toccare gli snapshot già pubblicati (sono immutabili, PUB-4) — il nuovo titolo comparirà solo dal prossimo snapshot in poi. Verifica che non ci sia una vista "live" che aggiorni per errore uno snapshot passato.

## 4. Frontend (Workspace)

1. **Pulsante "+ Nuova canzone"**, nell'intestazione del Workspace, accanto a "Esegui algoritmo" (§13.1 punto 3 del PRD). Apre un `Dialog` (shadcn) con `title`, `tonality`, `public_notes` (componenti `Input`/`Textarea` già in uso, `react-hook-form` + `zod` come per gli altri form). Alla conferma: crea il brano, chiude il dialog, **espande automaticamente** il nuovo brano in fondo alla scaletta e scrolla fino a lì.

2. **Editor slot per il brano appena creato**: stesso pannello di espansione usato per ogni altro brano (§13.2), già pronto a mostrare "0 slot, 0/0 obbligatori coperti" e il pulsante per aggiungere uno slot (DOM-10 lo prevede già per brani esistenti — qui semplicemente il brano parte vuoto).

3. **Candidatura manuale**, nel pannello di uno slot: un campo di ricerca che filtra i musicisti già presenti nella Confettura (componenti shadcn `Command` + `Popover`, pattern "combobox" — vedi la documentazione shadcn se non già installati: `npx shadcn@latest add command popover`). Selezionando un musicista, chiama `POST /api/applications`; il musicista compare come chip candidato, esattamente come se venisse dal CSV — **da qui in poi il flusso è quello già esistente** (click per assegnare, drag-and-drop, blocco).

4. **Titolo modificabile inline**: nell'header di ogni brano (non solo quelli nuovi), click sul titolo lo trasforma in un campo di testo; Invio o click fuori salva (`PATCH /api/songs/{id}`), Esc annulla. Nessun pulsante "modifica" separato: è più veloce per un admin che lo farà spesso durante la prima sistemazione della scaletta.

5. Dopo ogni operazione di questa sezione, invalida la query di `GET /api/confetture/{id}/workspace` (regola generale già in `AGENTS.md`): il nuovo brano/slot/candidatura deve riflettersi subito in analytics, filtri e stato derivato, senza ricaricare la pagina.

## 5. Criteri di accettazione

**A24 — Brano aggiunto dopo l'import.** Dato un CSV già approvato, quando l'admin crea un nuovo brano dal Workspace, allora il brano compare in fondo alla scaletta, senza `source_item_id`, senza slot e senza candidature; l'admin può aggiungere slot e candidature manuali esattamente come per un brano importato, e una volta che ogni slot obbligatorio ha almeno una candidatura, l'algoritmo lo elabora **senza alcuna differenza** rispetto ai brani importati (nessuna eccezione nel codice dell'algoritmo: `source_item_id` non entra mai nelle regole di `01-algoritmo.md`).

**A25 — Modifica titolo.** Dato un brano qualsiasi (importato o manuale), quando l'admin ne modifica il titolo, allora `position`, slot, candidature, assegnazioni e snapshot già pubblicati restano invariati; un titolo vuoto o solo spazi viene rifiutato con messaggio chiaro.

**A26 — Candidatura manuale duplicata.** Dato un musicista già candidato a uno slot, quando l'admin tenta di aggiungerlo di nuovo da questa interfaccia, allora riceve un avviso ("già candidato/a") e nessuna riga duplicata viene creata.

## 6. Prompt pronto per il tuo assistente AI

```
Contesto: leggi AGENTS.md e docs/05-feature-canzone-manuale.md per intero.
Obiettivo: implementare la feature descritta (aggiungere una canzone dopo l'import
già approvato, modificare il titolo di qualunque brano).
Prima di scrivere codice: verifica se POST /api/confetture/{id}/structure/manual-song
e PATCH /api/songs/{id} hanno già le condizioni descritte al §3.1 e §3.4; dimmi cosa
trovi prima di modificare qualcosa.
Poi elenca i file che creerai/modificherai (backend e frontend) e i test (A24, A25, A26).
Aspetta il mio ok prima di implementare.
```

Non servono migrazioni del database: tutti i campi necessari (`source_item_id` nullable, `applications.source`) esistono già nello schema di `docs/PRD_v2.md` §18.
