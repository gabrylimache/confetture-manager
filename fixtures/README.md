# Fixture di esempio (dati completamente inventati)

Nessuna riga deriva da persone reali. Non inserire mai dati reali in questa cartella.

## Set 1 — semplice
- `form-structure.example.json`, `responses.example.csv` — 3 brani, 6 musicisti, formato base.

## Set 2 — realistico (replica il layout e le anomalie del CSV reale di Google Forms)
- `form-structure.realistic.json` — struttura nel formato prodotto da `apps-script/export-form-structure.gs`.
- `responses.realistic.csv` — stesse colonne del CSV reale: `Informazioni cronologiche`, `Indirizzo email`, **strumenti (prima del nome!)**, `Nome e Cognome`, colonne-brano, **colonna finale di commenti generali**.
- `responses.broken-truncated.csv` — come sopra ma l'ultima riga è troncata a metà di un campo tra virgolette (deve essere respinta come "riga non interpretabile").

**Anomalie volute (ciascuna = un test di regressione):**
| Anomalia | Dove | Comportamento atteso |
|---|---|---|
| Intestazioni **corrotte** (`SÃ¬, si puÃ²`, `PassÃ ' Nu Guaio`, `dignitÃ `) | header | il sistema le abbina ai titoli corretti del Form **dopo riparazione proposta**, e l'admin conferma |
| Timestamp `12/09/2026 1.34.47` (ora con punti, senza zero iniziale) | col. 1 | salvato come testo, ignorato dalle regole |
| Colonna strumenti **prima** del nome | col. 3 / 4 | il mapping lo gestisce (ruoli assegnati a mano nel wizard) |
| Colonna finale di commenti (non è un brano) | ultima | ruolo "commento generale" del musicista |
| Nomi con spazi finali / minuscole (`persona cinque `) | nome | trim degli spazi ai bordi; maiuscole invariate |
| Testo "Altro" dopo le opzioni (`Voce, Se possibile un semitono sotto `) | celle | una candidatura Voce + commento `Se possibile un semitono sotto` |
| Nomi strumento diversi tra brani per lo stesso ruolo (`Chitarra 2`, `Chitarra 2 (Solo)`, `Chitarra 2/solo`) | celle | ogni brano ha le proprie opzioni: match per brano |
| Opzione facoltativa `Chitarra 2 (opzionale)` | struttura | slot proposto come **facoltativo** (parola chiave "opzional") |
| Opzione con parentesi/apostrofo `Voce F (+3 rispetto all'originale)` | struttura/celle | riconosciuta per intero |
| Musicista che si candida a più strumenti nello stesso brano (`Basso, Chitarra Ritmica, Chitarra 2, Cori`) | celle | 4 candidature; l'algoritmo ne assegnerà al più 1 non vocale + Cori |
